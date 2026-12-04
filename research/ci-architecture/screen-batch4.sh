#!/usr/bin/env bash
# Research only. All test selectors are fixed smoke probes, not a production policy.
set -euo pipefail
mode="$1"
evidence="$GITHUB_WORKSPACE/batch4-evidence"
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
assert len(cases) > 0 and (expected < 0 or len(cases) == expected), (label, len(cases), expected)
(out / (label + ".json")).write_text(json.dumps(sorted(cases), indent=2))
print(label, len(cases), "PASS")
PY
}
clear_reports() {
    rm -rf quickfixj-core/target/surefire-reports
    rm -f quickfixj-core/target/jacoco.exec
}

case "$mode" in
  producer)
    stage build mvn -pl quickfixj-orchestration,quickfixj-messages/quickfixj-messages-all,quickfixj-core -am install -DskipTests
    stage pack pack
    ;;
  rest)
    stage restore restore
    clear_reports
    stage rest mvn -pl quickfixj-core '-Dtest=org.quickfixj.jmx.mbean.session.SessionAdminTest,org.quickfixj.jmx.mbean.ObjectNameFactoryTest,org.quickfixj.jmx.openmbean.CompositeTypeFactoryTest,quickfix.FieldMapTest,quickfix.SleepycatStoreTest,quickfix.LogUtilTest,quickfix.SessionLogonSeqNumIssue902Test,quickfix.mina.HttpProxyTest,quickfix.mina.message.FIXMessageDecoderTest,quickfix.mina.message.FIXMessageCodecRoundTripTest,quickfix.mina.message.FIXProtocolCodecFactoryTest,quickfix.mina.message.FIXMessageEncoderTest,quickfix.mina.LostLogoutTest,quickfix.mina.SessionConnectorTest,quickfix.mina.SocksProxyTest,quickfix.mina.SingleThreadedEventHandlingStrategyTest,quickfix.mina.ThreadPerSessionEventHandlingStrategyTest,quickfix.mina.CriticalSessionProtocolExceptionTest,quickfix.mina.WatermarkTrackerTest,quickfix.mina.acceptor.DynamicAcceptorSessionProviderTest,quickfix.mina.acceptor.AcceptorIoHandlerTest,quickfix.mina.initiator.DynamicSessionThreadLeakTest,quickfix.mina.initiator.HostResolutionStrategyTest,quickfix.mina.initiator.IoSessionInitiatorTest,quickfix.mina.initiator.InitiatorIoHandlerTest,quickfix.mina.ProtocolFactoryTest,quickfix.mina.IoSessionResponderTest,quickfix.mina.ssl.SSLContextFactoryTest,quickfix.mina.ssl.SSLSupportTest,quickfix.mina.ssl.SecureSocketTest,quickfix.mina.ssl.SSLAndNonSSLTest,quickfix.mina.ssl.AcceptorSslFilterTest,quickfix.mina.ssl.SSLContextProviderTest,quickfix.mina.ssl.X509TrustManagerWrapperTest,quickfix.mina.ssl.InitiatorSslFilterTest,quickfix.mina.LostLogoutThreadedTest,quickfix.JdbcStoreLegacyTest,quickfix.ApplicationFunctionalAdapterTest,quickfix.DefaultSessionFactoryTest,quickfix.DefaultSessionScheduleTest,quickfix.JdbcLogLegacyTest,quickfix.MessageComponentTest,quickfix.SocketAcceptorTest,quickfix.JdbcLogTest,quickfix.SessionResetTest,quickfix.FileLogTest,quickfix.test.util.ExpectedTestFailureTest,quickfix.test.acceptance.resynch.ResynchTest,quickfix.test.acceptance.RegularExpressionTest,quickfix.SocketInitiatorTest,quickfix.ApplicationExtendedFunctionalAdapterTest,quickfix.RepeatingGroupTest,quickfix.ScreenLogTest,quickfix.MessageUtilsTest,quickfix.DataDictionaryTest,quickfix.FileStoreZeroMemTest,quickfix.CachedFileStoreTest,quickfix.MessageTest,quickfix.SessionStateTest,quickfix.CompositeLogTest,quickfix.SessionSettingsTest,quickfix.MultiAcceptorTest,quickfix.FieldTest,quickfix.SessionScheduleTest,quickfix.FileStoreLowMemTest,quickfix.BigDecimalFieldTest,quickfix.SessionTest,quickfix.MemoryStoreTest,quickfix.ExceptionTest,quickfix.ListenerSupportTest,quickfix.FileStoreTest,quickfix.MessageCrackerTest,quickfix.SLF4JLogTest,quickfix.DefaultDataDictionaryProviderTest,quickfix.NoopStoreTest,quickfix.DefaultMessageFactoryTest,quickfix.JdbcStoreTest' jacoco:prepare-agent surefire:test jacoco:report
    inventory rest 717
    ;;
  ssl-concurrent)
    stage restore restore
    clear_reports
    stage disconnect-1 mvn -pl quickfixj-core -Dtest=SessionDisconnectConcurrentlyTest jacoco:prepare-agent surefire:test jacoco:report
    inventory disconnect-1 2
    clear_reports
    stage disconnect-2 mvn -pl quickfixj-core -Dtest=SessionDisconnectConcurrentlyTest jacoco:prepare-agent surefire:test jacoco:report
    inventory disconnect-2 2
    cmp "$evidence/disconnect-1.json" "$evidence/disconnect-2.json"
    clear_reports
    stage ssl mvn -pl quickfixj-core -Dtest=SSLCertificateTest jacoco:prepare-agent surefire:test jacoco:report
    inventory ssl 48
    ;;
  acceptance-0|acceptance-1)
    stage restore restore
    clear_reports
    stage "$mode" mvn -pl quickfixj-core -Dtest=AcceptanceTestSuite "-Dci.acceptance.shard=${mode##*-}" jacoco:prepare-agent surefire:test jacoco:report
    inventory "$mode" -1
    ;;
  *) echo "Unknown mode: $mode" >&2; exit 2 ;;
esac
cat "$evidence/times.tsv"
