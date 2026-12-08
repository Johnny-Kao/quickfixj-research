package quickfix;

import org.junit.Test;
import quickfix.field.BeginString;
import quickfix.field.EncryptMethod;
import quickfix.field.HeartBtInt;
import quickfix.field.MsgSeqNum;
import quickfix.field.MsgType;
import quickfix.field.SenderCompID;
import quickfix.field.SendingTime;
import quickfix.field.TargetCompID;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.*;

/**
 * Research regression: a fast counterparty may deliver Logon response
 * while the outgoing network send has not returned to the initiator.
 * The receive path must not reject this valid response.
 */
public class SessionLogonDuplexConcurrencyTest {

    @Test(timeout = 15000)
    public void logonResponseRacesOutgoingSendCompletion() throws Exception {
        final SessionID id = new SessionID(FixVersions.BEGINSTRING_FIX44, "SENDER", "TARGET");
        final ExecutorService receiveExecutor = Executors.newSingleThreadExecutor();
        final CountDownLatch receiving = new CountDownLatch(1);
        final CountDownLatch responseFinished = new CountDownLatch(1);
        final AtomicReference<Future<?>> receiver = new AtomicReference<>();

        try (Session session = new SessionFactoryTestSupport.Builder()
                .setSessionId(id)
                .setApplication(new UnitTestApplication())
                .setIsInitiator(true)
                .build()) {
            session.setResponder(new Responder() {
                @Override
                public boolean send(String raw) {
                    try {
                        final Message request = new Message(raw);
                        final Message response = new DefaultMessageFactory()
                                .create(id.getBeginString(), MsgType.LOGON);
                        response.setInt(EncryptMethod.FIELD, EncryptMethod.NONE_OTHER);
                        response.setInt(HeartBtInt.FIELD, request.getInt(HeartBtInt.FIELD));
                        final Message.Header header = response.getHeader();
                        header.setString(BeginString.FIELD, id.getBeginString());
                        header.setString(SenderCompID.FIELD, id.getSenderCompID());
                        header.setString(TargetCompID.FIELD, id.getTargetCompID());
                        header.setInt(MsgSeqNum.FIELD, 1);
                        header.setUtcTimeStamp(SendingTime.FIELD,
                                SystemTime.getLocalDateTime(), UtcTimestampPrecision.MILLIS);

                        receiver.set(receiveExecutor.submit(() -> {
                            receiving.countDown();
                            try {
                                session.next(response);
                            } catch (Exception e) {
                                throw new RuntimeException(e);
                            } finally {
                                responseFinished.countDown();
                            }
                        }));
                        assertTrue("receiver did not start", receiving.await(2, TimeUnit.SECONDS));

                        // Simulate an outgoing send that has queued bytes but has not
                        // returned. The receiver runs independently during this interval.
                        // The fixed implementation blocks only the state check, not I/O.
                        responseFinished.await(250, TimeUnit.MILLISECONDS);
                        return true;
                    } catch (Exception e) {
                        throw new RuntimeException(e);
                    }
                }

                @Override
                public void disconnect() {}

                @Override
                public String getRemoteAddress() { return "duplex-test"; }
            });
            session.logon();
            session.next();
            Future<?> work = receiver.get();
            assertNotNull("network send was not invoked", work);
            work.get(5, TimeUnit.SECONDS);
            assertTrue("valid Logon response must establish session", session.isLoggedOn());
        } finally {
            receiveExecutor.shutdownNow();
            assertTrue("receiver threads did not terminate",
                    receiveExecutor.awaitTermination(3, TimeUnit.SECONDS));
        }
    }
    @Test(timeout = 15000)
    public void failedOutgoingLogonMustNotPublishSentState() throws Exception {
        final SessionID id = new SessionID(FixVersions.BEGINSTRING_FIX44, "FAILED", "TARGET");
        try (Session session = new SessionFactoryTestSupport.Builder()
                .setSessionId(id)
                .setApplication(new UnitTestApplication())
                .setIsInitiator(true)
                .build()) {
            session.setResponder(new Responder() {
                @Override
                public boolean send(String raw) { return false; }

                @Override
                public void disconnect() { }

                @Override
                public String getRemoteAddress() { return "send-failed"; }
            });
            session.logon();
            session.next();
            assertFalse("a rejected send must not establish Logon", session.isLoggedOn());
            final java.lang.reflect.Field stateField = Session.class.getDeclaredField("state");
            stateField.setAccessible(true);
            final SessionState state = (SessionState) stateField.get(session);
            assertTrue("failed send must leave Logon retry possible", state.isLogonSendNeeded());
        }
    }

}
