#!/usr/bin/env bash
# Research-only screening, not an acceptance criterion for production CI.
set -euo pipefail
evidence="$GITHUB_WORKSPACE/evidence"
mkdir -p "$evidence"
if [[ ! -f "$evidence/times.tsv" ]]; then
  printf 'stage\tseconds\texit\n' > "$evidence/times.tsv"
fi
timed() {
  local label="$1" start="$SECONDS" rc=0
  shift
  "$@" 2>&1 | tee "$evidence/$label.log" || rc=$?
  printf '%s\t%s\t%s\n' "$label" "$((SECONDS-start))" "$rc" >> "$evidence/times.tsv"
  return "$rc"
}
maven() {
  ./mvnw -B -V -Dmaven.javadoc.skip=true -PskipBundlePlugin,minimal-fix-latest \
    "-Djava.util.logging.config.file=$PWD/quickfixj-core/src/test/resources/logging.properties" \
    -Dhttp.keepAlive=false -Dmaven.wagon.http.pool=false \
    -Dmaven.wagon.httpconnectionManager.ttlSeconds=120 "$@"
}
build() {
  maven -pl quickfixj-orchestration,quickfixj-messages/quickfixj-messages-all,quickfixj-core -am install -DskipTests "$@"
}
smoke() {
  local label="$1" suites="$2"
  shift 2
  timed "$label" maven -pl quickfixj-core "-Dtest=$suites" "$@" \
    jacoco:prepare-agent surefire:test jacoco:report
}
capture() {
  local dest="$1"
  mkdir -p "$dest"
  cp quickfixj-core/target/surefire-reports/TEST-*.xml "$dest/"
  rm quickfixj-core/target/surefire-reports/TEST-*.xml
  rm -f quickfixj-core/target/jacoco.exec
}
inventory() {
  python3 - "$@" <<'PY'
import collections, pathlib, sys, xml.etree.ElementTree as ET
def load(directory):
    counts = collections.Counter()
    for p in pathlib.Path(directory).glob("TEST-*.xml"):
        root = ET.parse(p).getroot()
        cases = root.findall("testcase")
        assert len(cases) == int(root.attrib["tests"]), p
        for case in cases:
            assert not any(case.find(s) is not None for s in ("failure", "error", "skipped")), p
            counts[(case.attrib["classname"], case.attrib["name"])] += 1
    assert counts, directory
    return counts
baseline = load(sys.argv[1])
for other in sys.argv[2:]:
    candidate = load(other)
    assert candidate == baseline, (other, baseline-candidate, candidate-baseline)
print("Matched named test inventory:", sum(baseline.values()))
PY
}
case "$1" in
  cache)
    # Same runner, separate clean checkouts; only the Maven repository is shared.
    repo="$RUNNER_TEMP/screen-m2"
    cd "$GITHUB_WORKSPACE/work-a"
    timed cold-build build "-Dmaven.repo.local=$repo"
    smoke cold-smoke DataDictionaryTest,JdbcStoreTest "-Dmaven.repo.local=$repo"
    capture "$evidence/cold"
    cd "$GITHUB_WORKSPACE/work-b"
    timed warm-build build "-Dmaven.repo.local=$repo" -o
    smoke warm-smoke DataDictionaryTest,JdbcStoreTest "-Dmaven.repo.local=$repo" -o
    capture "$evidence/warm"
    inventory "$evidence/cold" "$evidence/warm"
    du -sh "$repo"
    ;;
  grouping)
    cd "$GITHUB_WORKSPACE/work"
    timed build build
    for suite in DataDictionaryTest JdbcStoreTest DefaultMessageFactoryTest MemoryStoreTest; do
      smoke "separate-$suite" "$suite"
      capture "$evidence/separate"
    done
    smoke grouped DataDictionaryTest,JdbcStoreTest,DefaultMessageFactoryTest,MemoryStoreTest
    capture "$evidence/grouped"
    inventory "$evidence/separate" "$evidence/grouped"
    smoke two-forks DataDictionaryTest,JdbcStoreTest,DefaultMessageFactoryTest,MemoryStoreTest -DforkCount=2
    capture "$evidence/two-forks"
    inventory "$evidence/separate" "$evidence/two-forks"
    ;;
  artifact-produce)
    cd "$GITHUB_WORKSPACE/work"
    timed build build
    bundle="$GITHUB_WORKSPACE/build-bundle"
    mkdir -p "$bundle"
    version="$(python3 -c 'import xml.etree.ElementTree as E; print(E.parse("pom.xml").getroot().findtext("{http://maven.apache.org/POM/4.0.0}version"))')"
    git rev-parse HEAD > "$bundle/source"
    java -version 2> "$bundle/java"
    (cd quickfixj-core/target && find classes test-classes -type f -print0 | sort -z | xargs -0 sha256sum) > "$bundle/classes.sha256"
    # Only this checkout's Core bytecode/resources and project SNAPSHOT dependencies.
    (cd "$HOME/.m2/repository" && find org/quickfixj -type d -name "$version" -print0) > "$bundle/repo-paths"
    test -s "$bundle/repo-paths"
    timed pack-core tar -czf "$bundle/core.tar.gz" -C quickfixj-core/target classes test-classes
    timed pack-repo tar -czf "$bundle/repo.tar.gz" -C "$HOME/.m2/repository" --null -T "$bundle/repo-paths"
    (cd "$bundle" && sha256sum core.tar.gz repo.tar.gz > bundle.sha256)
    du -h "$bundle/"*.tar.gz
    smoke producer-smoke DataDictionaryTest,JdbcStoreTest
    capture "$bundle/expected"
    inventory "$bundle/expected"
    ;;
  artifact-consume)
    cd "$GITHUB_WORKSPACE/work"
    bundle="$GITHUB_WORKSPACE/build-bundle"
    test "$(git rev-parse HEAD)" = "$(cat "$bundle/source")"
    java -version 2> "$evidence/java"
    cmp "$evidence/java" "$bundle/java"
    (cd "$bundle" && sha256sum -c bundle.sha256)
    mkdir -p quickfixj-core/target "$HOME/.m2/repository"
    timed unpack-core tar -xzf "$bundle/core.tar.gz" -C quickfixj-core/target
    timed unpack-repo tar -xzf "$bundle/repo.tar.gz" -C "$HOME/.m2/repository"
    (cd quickfixj-core/target && sha256sum -c "$bundle/classes.sha256") > "$evidence/identity.log"
    smoke consumer-smoke DataDictionaryTest,JdbcStoreTest
    capture "$evidence/actual"
    inventory "$bundle/expected" "$evidence/actual"
    ;;
  *) exit 2 ;;
esac
