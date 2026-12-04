#!/usr/bin/env bash
# Research only. All test selectors are fixed smoke probes, not a production policy.
set -euo pipefail
mode="$1"
evidence="$GITHUB_WORKSPACE/stage2-evidence"
bundle="$GITHUB_WORKSPACE/build-bundle"
mkdir -p "$evidence"
printf 'stage\tseconds\texit\n' > "$evidence/times.tsv"
repo="$HOME/.m2/repository"
if [[ "$mode" == cold ]]; then repo="$RUNNER_TEMP/empty-maven-repository"; fi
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
if [[ "$mode" == producer || "$mode" == cold ]]; then
    stage build mvn -pl quickfixj-orchestration,quickfixj-messages/quickfixj-messages-all,quickfixj-core -am install -DskipTests
    if [[ "$mode" == producer ]]; then stage pack pack; fi
else
    stage restore restore
fi
# Clear any old reports before measuring the selected inventory.
rm -rf quickfixj-core/target/surefire-reports
if [[ "$mode" == combined ]]; then
    stage combined mvn -pl quickfixj-core -Dtest=DataDictionaryTest,JdbcStoreTest jacoco:prepare-agent surefire:test jacoco:report
else
    stage dictionary mvn -pl quickfixj-core -Dtest=DataDictionaryTest jacoco:prepare-agent surefire:test jacoco:report
    stage jdbc mvn -pl quickfixj-core -Dtest=JdbcStoreTest jacoco:prepare-agent surefire:test jacoco:report
fi
python3 - "$evidence" <<'PY'
import json, pathlib, sys, xml.etree.ElementTree as ET
out = pathlib.Path(sys.argv[1])
inventory = []
for name, count in (("DataDictionaryTest", 28), ("JdbcStoreTest", 12)):
    path = pathlib.Path("quickfixj-core/target/surefire-reports/TEST-quickfix." + name + ".xml")
    root = ET.parse(path).getroot()
    assert int(root.attrib["tests"]) == count
    assert not any(int(root.get(k, "0")) for k in ("failures", "errors", "skipped"))
    cases = root.findall("testcase")
    assert len(cases) == count
    inventory.extend((c.attrib["classname"], c.attrib["name"]) for c in cases)
    print(name, count, "PASS")
(out / "inventory.json").write_text(json.dumps(sorted(inventory), indent=2))
PY
cat "$evidence/times.tsv"
