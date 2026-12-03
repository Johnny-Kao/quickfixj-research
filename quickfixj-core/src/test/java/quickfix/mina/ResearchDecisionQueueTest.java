package quickfix.mina;

import org.junit.Test;

import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public class ResearchDecisionQueueTest {
    @Test
    public void emptyQueueRestoresNormalReadState() throws Exception {
        AtomicInteger resumed = new AtomicInteger();
        AtomicInteger suspended = new AtomicInteger();
        WatermarkTracker<Integer, Void> tracker = WatermarkTracker.newMono(
                new ArrayBlockingQueue<>(8), 0, 3,
                resumed::incrementAndGet, suspended::incrementAndGet);
        tracker.put(1);
        tracker.put(2);
        assertFalse(tracker.isSuspended());
        tracker.put(3);
        assertTrue(tracker.isSuspended());
        assertEquals(1, suspended.get());
        assertEquals(Integer.valueOf(1), tracker.poll(1, TimeUnit.SECONDS));
        assertEquals(Integer.valueOf(2), tracker.poll(1, TimeUnit.SECONDS));
        assertTrue(tracker.isSuspended());
        assertEquals(Integer.valueOf(3), tracker.poll(1, TimeUnit.SECONDS));
        assertFalse(tracker.isSuspended());
        assertEquals(1, resumed.get());
        tracker.put(4);
        assertEquals(Integer.valueOf(4), tracker.poll(1, TimeUnit.SECONDS));
        assertEquals(1, resumed.get());
    }
}
