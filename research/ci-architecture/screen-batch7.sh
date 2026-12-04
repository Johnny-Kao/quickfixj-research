#!/usr/bin/env bash
# Research only. All test selectors are fixed smoke probes, not a production policy.
set -euo pipefail
mode="$1"
evidence="$GITHUB_WORKSPACE/batch7-evidence"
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
  ssl-0-a|ssl-0-b|ssl-1-a|ssl-1-b)
    stage restore restore
    clear_reports
    shard="${mode:4:1}"
    case "$mode" in
      *-a) methods='shouldFailIndividualSessionsWhenInvalidCertificatesUsed,shouldFailWhenUsingBadClientCertificate,shouldFailWhenUsingEmptyClientTruststore,shouldFailWhenUsingEmptyServerTrustore,shouldAuthenticateServerAndClientCertificates,shouldAuthenticateServerCertificate,shouldLoginViaSocks4aProxy,shouldLoginViaSocks5Proxy,shouldSendServerNameWhenProxyDisabledSniEnabledHostNameNotProvided,shouldSendServerNameWhenProxyEnabledSniDisabledHostNameNotProvided,shouldSendServerNameWhenProxyEnabledSniEnabledHostNameNotProvided'; expected=11 ;;
      *-b) methods='shouldAuthenticateServerNameUsingSANExtension,shouldAuthenticateServerAndClientCertificatesForIndividualSessions,shouldFailWhenHostnameDoesNotMatchServerName,shouldFailWhenUsingBadServerCertificate,shouldFailWhenUsingEmptyServerKeyStore,shouldConnectDifferentTypesOfSessions,shouldAuthenticateServerAndClientCertificatesWhenUsingDifferentKeystoreFormats,shouldAuthenticateServerNameUsingServerCommonName,shouldLoginViaSocks4Proxy,shouldNotSendServerNameWhenProxyDisabledSniDisabledHostNameProvided,shouldSendServerNameWhenProxyDisabledSniEnabledHostNameProvided,shouldSendServerNameWhenProxyEnabledSniDisabledHostNameProvided,shouldSendServerNameWhenProxyEnabledSniEnabledHostNameProvided'; expected=13 ;;
    esac
    stage "$mode" mvn -pl quickfixj-core -Dtest=SSLCertificateTest "-Dci.ssl.shard=$shard" "-Dci.ssl.methods=$methods" jacoco:prepare-agent surefire:test jacoco:report
    inventory "$mode" "$expected"
    ;;
  standard)
    stage restore restore
    clear_reports
    stage rest mvn -pl quickfixj-core '-Dtest=org.quickfixj.jmx.mbean.session.SessionAdminTest,org.quickfixj.jmx.mbean.ObjectNameFactoryTest,org.quickfixj.jmx.openmbean.CompositeTypeFactoryTest,quickfix.FieldMapTest,quickfix.SleepycatStoreTest,quickfix.LogUtilTest,quickfix.SessionLogonSeqNumIssue902Test,quickfix.mina.HttpProxyTest,quickfix.mina.message.FIXMessageDecoderTest,quickfix.mina.message.FIXMessageCodecRoundTripTest,quickfix.mina.message.FIXProtocolCodecFactoryTest,quickfix.mina.message.FIXMessageEncoderTest,quickfix.mina.LostLogoutTest,quickfix.mina.SessionConnectorTest,quickfix.mina.SocksProxyTest,quickfix.mina.SingleThreadedEventHandlingStrategyTest,quickfix.mina.ThreadPerSessionEventHandlingStrategyTest,quickfix.mina.CriticalSessionProtocolExceptionTest,quickfix.mina.WatermarkTrackerTest,quickfix.mina.acceptor.DynamicAcceptorSessionProviderTest,quickfix.mina.acceptor.AcceptorIoHandlerTest,quickfix.mina.initiator.DynamicSessionThreadLeakTest,quickfix.mina.initiator.HostResolutionStrategyTest,quickfix.mina.initiator.IoSessionInitiatorTest,quickfix.mina.initiator.InitiatorIoHandlerTest,quickfix.mina.ProtocolFactoryTest,quickfix.mina.IoSessionResponderTest,quickfix.mina.ssl.SSLContextFactoryTest,quickfix.mina.ssl.SSLSupportTest,quickfix.mina.ssl.SecureSocketTest,quickfix.mina.ssl.SSLAndNonSSLTest,quickfix.mina.ssl.AcceptorSslFilterTest,quickfix.mina.ssl.SSLContextProviderTest,quickfix.mina.ssl.X509TrustManagerWrapperTest,quickfix.mina.ssl.InitiatorSslFilterTest,quickfix.mina.LostLogoutThreadedTest,quickfix.JdbcStoreLegacyTest,quickfix.ApplicationFunctionalAdapterTest,quickfix.DefaultSessionFactoryTest,quickfix.DefaultSessionScheduleTest,quickfix.JdbcLogLegacyTest,quickfix.MessageComponentTest,quickfix.SocketAcceptorTest,quickfix.JdbcLogTest,quickfix.SessionResetTest,quickfix.FileLogTest,quickfix.test.util.ExpectedTestFailureTest,quickfix.test.acceptance.resynch.ResynchTest,quickfix.test.acceptance.RegularExpressionTest,quickfix.SocketInitiatorTest,quickfix.ApplicationExtendedFunctionalAdapterTest,quickfix.RepeatingGroupTest,quickfix.ScreenLogTest,quickfix.MessageUtilsTest,quickfix.DataDictionaryTest,quickfix.FileStoreZeroMemTest,quickfix.CachedFileStoreTest,quickfix.MessageTest,quickfix.SessionStateTest,quickfix.CompositeLogTest,quickfix.SessionSettingsTest,quickfix.MultiAcceptorTest,quickfix.FieldTest,quickfix.SessionScheduleTest,quickfix.FileStoreLowMemTest,quickfix.BigDecimalFieldTest,quickfix.SessionTest,quickfix.MemoryStoreTest,quickfix.ExceptionTest,quickfix.ListenerSupportTest,quickfix.FileStoreTest,quickfix.MessageCrackerTest,quickfix.SLF4JLogTest,quickfix.DefaultDataDictionaryProviderTest,quickfix.NoopStoreTest,quickfix.DefaultMessageFactoryTest,quickfix.JdbcStoreTest' -Dci.network.eventWait=true -Dci.network.callbackWait=true -Dci.event.lifecycleWait=true jacoco:prepare-agent surefire:test jacoco:report
    inventory rest 717
    cp -r quickfixj-core/target/surefire-reports "$evidence/reports-rest"
    cp quickfixj-core/target/jacoco.exec "$evidence/rest.exec"
    clear_reports
    stage disconnect mvn -pl quickfixj-core -Dtest=SessionDisconnectConcurrentlyTest jacoco:prepare-agent surefire:test jacoco:report
    inventory disconnect 2
    ;;
  network-ab|network-ba)
    stage restore restore
    if [[ "$mode" == network-ab ]]; then order="false true"; else order="true false"; fi
    for enabled in $order; do
      clear_reports
      stage "network-$enabled" mvn -pl quickfixj-core -Dtest=HttpProxyTest,SocketInitiatorTest,SingleThreadedEventHandlingStrategyTest,HostResolutionStrategyTest "-Dci.network.eventWait=$enabled" "-Dci.network.callbackWait=$enabled" "-Dci.event.lifecycleWait=$enabled" jacoco:prepare-agent surefire:test jacoco:report
      inventory "network-$enabled" 35
      cp -r quickfixj-core/target/surefire-reports "$evidence/reports-$enabled"
      cp quickfixj-core/target/jacoco.exec "$evidence/network-$enabled.exec"
    done
    ;;
  *) echo "Unknown mode: $mode" >&2; exit 2 ;;
esac
if [[ "$mode" != producer ]]; then
    python3 - "$evidence" <<'PY'
import json, pathlib, sys, xml.etree.ElementTree as ET
out = pathlib.Path(sys.argv[1])
cases = []
for path in sorted(pathlib.Path("quickfixj-core/target/surefire-reports").glob("TEST-*.xml")):
    suite = ET.parse(path).getroot()
    for case in suite.findall("testcase"):
        cases.append((case.attrib["classname"], case.attrib["name"], float(case.get("time", "0"))))
    for tag in ("system-out", "system-err"):
        node = suite.find(tag)
        if node is not None and node.text:
            with (out / "captured-output.txt").open("a") as target:
                for line in node.text.splitlines():
                    if "CI_ACCEPTANCE_GROUP " in line:
                        target.write(line + "\n")
(out / "case-times.json").write_text(json.dumps(cases, indent=2))
for case in sorted(cases, key=lambda x: -x[2])[:15]:
    print("PROFILE", *case)
PY
fi
cat "$evidence/times.tsv"
