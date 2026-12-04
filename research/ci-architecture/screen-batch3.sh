#!/usr/bin/env bash
# Research only. All test selectors are fixed smoke probes, not a production policy.
set -euo pipefail
mode="$1"
evidence="$GITHUB_WORKSPACE/batch3-evidence"
bundle="$GITHUB_WORKSPACE/build-bundle"
mkdir -p "$evidence"
printf 'stage\tseconds\texit\n' > "$evidence/times.tsv"
repo="$HOME/.m2/repository"

stage() {
    local name="$1" start="$SECONDS" rc=0
    shift
    "$@" 2>&1 | tee "$evidence/$name.log" || rc=$?
    printf '%s\t%s\t%s\n' "$name" "$((SECONDS-start))" "$rc" >> "$evidence/times.tsv"
    return "$rc"
}
mvn() {
    ./mvnw -B -V "-Dmaven.repo.local=$repo" -Dmaven.javadoc.skip=true \
      -PskipBundlePlugin,minimal-fix-latest \
      "-Djava.util.logging.config.file=$PWD/quickfixj-core/src/test/resources/logging.properties" \
      -Dhttp.keepAlive=false -Dmaven.wagon.http.pool=false \
      -Dmaven.wagon.httpconnectionManager.ttlSeconds=120 "$@"
}
identity() {
    git rev-parse HEAD
    java -version 2>&1
    find quickfixj-core/target/classes quickfixj-core/target/test-classes -type f -name '*.class' -print0 \
      | sort -z | xargs -0 sha256sum
}
version="$(python3 -c 'import xml.etree.ElementTree as E; print(E.parse("pom.xml").getroot().findtext("{http://maven.apache.org/POM/4.0.0}version"))')"
pack() {
    mkdir -p "$bundle"
    identity > "$bundle/identity.txt"
    tar -czf "$bundle/core-target.tar.gz" quickfixj-core/target
    # Only same-version reactor installations, never the entire dependency cache.
    (
      cd "$repo"
      find org/quickfixj -mindepth 2 -maxdepth 2 -type d -name "$version" -print0 \
        | tar --null -T - -czf "$bundle/reactor-repo.tar.gz"
    )
    (cd "$bundle"; sha256sum core-target.tar.gz reactor-repo.tar.gz identity.txt > SHA256SUMS)
    du -b "$bundle"/*.tar.gz
}
restore() {
    (cd "$bundle"; sha256sum -c SHA256SUMS)
    tar -xzf "$bundle/core-target.tar.gz"
    mkdir -p "$repo"
    tar -xzf "$bundle/reactor-repo.tar.gz" -C "$repo"
    identity > "$evidence/restored-identity.txt"
    cmp "$bundle/identity.txt" "$evidence/restored-identity.txt"
}

pack_slim() {
    local slim="$GITHUB_WORKSPACE/build-slim"
    mkdir -p "$slim"
    cp "$bundle/core-target.tar.gz" "$bundle/identity.txt" "$slim/"
    (
      cd "$repo"
      find org/quickfixj -mindepth 3 -maxdepth 3 -type f -path "*/$version/*" \
        ! -name '*-sources.jar' ! -name '*-javadoc.jar' \
        ! -path '*/quickfixj-messages-all/*/*.jar' -print0 \
        | tar --null -T - -czf "$slim/reactor-repo.tar.gz"
    )
    (cd "$slim"; sha256sum core-target.tar.gz reactor-repo.tar.gz identity.txt > SHA256SUMS)
    du -b "$slim"/*.tar.gz
}
inventory() {
    python3 - "$evidence" "$1" "$2" <<'PY'
import json, pathlib, sys, xml.etree.ElementTree as ET
out, label, expected = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
cases = []
for path in sorted(pathlib.Path("quickfixj-core/target/surefire-reports").glob("TEST-*.xml")):
    suite = ET.parse(path).getroot()
    entries = suite.findall("testcase")
    assert len(entries) == int(suite.attrib["tests"]), path
    assert not any(int(suite.get(k, "0")) for k in ("failures", "errors", "skipped")), path
    for case in entries:
        assert all(case.find(k) is None for k in ("failure", "error", "skipped")), path
        cases.append((case.attrib["classname"], case.attrib["name"]))
assert len(cases) == expected, (label, len(cases), expected)
(out / (label + ".json")).write_text(json.dumps(sorted(cases), indent=2))
print(label, len(cases), "PASS")
PY
}
clear_reports() {
    rm -rf quickfixj-core/target/surefire-reports
    rm -f quickfixj-core/target/jacoco.exec
}
probe() {
    local label="$1" grouping="$2" transport="$3"
    local flags=()
    if [[ "$transport" == offline ]]; then flags=(-o); fi
    clear_reports
    if [[ "$grouping" == separate ]]; then
        stage "$label-dictionary" mvn "${flags[@]}" -pl quickfixj-core -Dtest=DataDictionaryTest jacoco:prepare-agent surefire:test jacoco:report
        stage "$label-jdbc" mvn "${flags[@]}" -pl quickfixj-core -Dtest=JdbcStoreTest jacoco:prepare-agent surefire:test jacoco:report
    else
        stage "$label-combined" mvn "${flags[@]}" -pl quickfixj-core -Dtest=DataDictionaryTest,JdbcStoreTest jacoco:prepare-agent surefire:test jacoco:report
    fi
    inventory "$label" 40
    if [[ "$label" != probe-1 ]]; then cmp "$evidence/probe-1.json" "$evidence/$label.json"; fi
}
case "$mode" in
  producer)
    stage build mvn -pl quickfixj-orchestration,quickfixj-messages/quickfixj-messages-all,quickfixj-core -am install -DskipTests
    stage full-pack pack
    stage slim-pack pack_slim
    ;;
  standard|acceptance)
    stage restore restore
    clear_reports
    if [[ "$mode" == standard ]]; then
        stage standard mvn -pl quickfixj-core -DskipAT=true jacoco:prepare-agent surefire:test jacoco:report
        inventory standard 767
    else
        stage acceptance mvn -pl quickfixj-core -Dtest=AcceptanceTestSuite jacoco:prepare-agent surefire:test jacoco:report
        inventory acceptance 960
    fi
    ;;
  probes)
    stage restore restore
    probe probe-1 combined online
    probe probe-2 separate online
    probe probe-3 combined offline
    probe probe-4 separate offline
    probe probe-5 separate offline
    probe probe-6 combined offline
    probe probe-7 separate online
    probe probe-8 combined online
    ;;
  *) echo "Unknown mode: $mode" >&2; exit 2 ;;
esac
cat "$evidence/times.tsv"
