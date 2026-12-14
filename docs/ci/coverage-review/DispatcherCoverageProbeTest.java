package quickfix.mina;

import org.junit.Test;
import quickfix.Message;
import quickfix.Session;
import quickfix.SessionID;
import static org.junit.Assert.*;
import static org.mockito.Mockito.*;

public class DispatcherCoverageProbeTest {
    private ThreadPerSessionEventHandlingStrategy.MessageDispatchingThread dispatcher() {
        Session session = mock(Session.class);
        when(session.getSessionID()).thenReturn(new SessionID("FIX.4.2", "COVERAGE", "PROBE"));
        ThreadPerSessionEventHandlingStrategy strategy =
                new ThreadPerSessionEventHandlingStrategy(null, 42);
        return strategy.createDispatcherThread(session);
    }

    @Test
    public void singleEndOfStream() {
        ThreadPerSessionEventHandlingStrategy.MessageDispatchingThread dispatcher = dispatcher();
        dispatcher.enqueue(new Message());
        assertEquals(1, dispatcher.getQueueSize());
        dispatcher.stopDispatcher();
        assertEquals(2, dispatcher.getQueueSize());
        assertTrue(dispatcher.isStopped());
    }

    @Test
    public void duplicateEndOfStreamIsIgnored() {
        ThreadPerSessionEventHandlingStrategy.MessageDispatchingThread dispatcher = dispatcher();
        dispatcher.enqueue(new Message());
        assertEquals(1, dispatcher.getQueueSize());
        dispatcher.stopDispatcher();
        assertEquals(2, dispatcher.getQueueSize());
        dispatcher.stopDispatcher();
        assertEquals(2, dispatcher.getQueueSize());
        assertTrue(dispatcher.isStopped());
    }
}
