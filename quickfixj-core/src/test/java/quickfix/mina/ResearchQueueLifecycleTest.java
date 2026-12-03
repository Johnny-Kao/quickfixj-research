package quickfix.mina;

import org.apache.mina.core.session.IoSession;
import org.junit.Test;
import quickfix.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static org.junit.Assert.*;
import static org.mockito.Mockito.*;

public class ResearchQueueLifecycleTest {
    @Test
    public void watermarkCallbacksOnOrdinaryQueueDrain() throws Exception {
        for (boolean multi : new boolean[]{false, true}) {
            Session session = mock(Session.class);
            IoSession io = mock(IoSession.class);
            IoSessionResponder responder = mock(IoSessionResponder.class);
            when(responder.getIoSession()).thenReturn(io);
            when(session.getResponder()).thenReturn(responder);
            when(session.getLog()).thenReturn(mock(Log.class));
            AtomicBoolean suspended = new AtomicBoolean(false);
            when(io.isReadSuspended()).thenAnswer(invocation -> suspended.get());
            doAnswer(invocation -> { suspended.set(true); return null; }).when(io).suspendRead();
            doAnswer(invocation -> { suspended.set(false); return null; }).when(io).resumeRead();
            BlockingQueue<Integer> queue = new LinkedBlockingQueue<>();
            QueueTracker<Integer> tracker = multi
                    ? QueueTrackers.newMultiSessionWatermarkTracker(queue, 0, 3, n -> session)
                    : QueueTrackers.newSingleSessionWatermarkTracker(queue, 0, 3, session);
            tracker.put(1);
            tracker.put(2);
            assertFalse(suspended.get());
            tracker.put(3);
            assertTrue(suspended.get());
            assertEquals(Integer.valueOf(1), tracker.poll(1, TimeUnit.SECONDS));
            assertEquals(Integer.valueOf(2), tracker.poll(1, TimeUnit.SECONDS));
            assertTrue(suspended.get());
            assertEquals(Integer.valueOf(3), tracker.poll(1, TimeUnit.SECONDS));
            assertFalse(suspended.get());
            verify(io, times(1)).suspendRead();
            verify(io, times(1)).resumeRead();
        }
    }

    @Test(timeout = 10000)
    public void ordinaryPendingWorkIsDrainedDuringShutdown() throws Exception {
        SessionSettings settings = new SessionSettings();
        SessionFactory factory = mock(SessionFactory.class);
        SessionConnector connector = new SessionConnector(settings, factory) {
            @Override public void start() {}
            @Override public void stop() {}
            @Override public void stop(boolean force) {}
        };
        Session session = mock(Session.class);
        when(session.getSessionID()).thenReturn(new SessionID("FIX.4.4", "LOCAL", "TEST"));
        connector.addDynamicSession(session);
        SingleThreadedEventHandlingStrategy strategy = new SingleThreadedEventHandlingStrategy(connector, 16);
        Message first = new Message();
        Message second = new Message();
        CountDownLatch entered = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        doAnswer(invocation -> {
            entered.countDown();
            if (!release.await(3, TimeUnit.SECONDS)) throw new AssertionError("callback did not release");
            return null;
        }).when(session).next(first);
        strategy.blockInThread();
        try {
            strategy.onMessage(session, first);
            assertTrue(entered.await(3, TimeUnit.SECONDS));
            strategy.onMessage(session, second);
            strategy.stopHandlingMessages(false);
        } finally {
            release.countDown();
            strategy.stopHandlingMessages(true);
        }
        verify(session, times(1)).next(first);
        verify(session, times(1)).next(second);
        assertEquals(0, strategy.getQueueSize());
    }
}
