package quickfix;

import org.junit.Test;
import org.quickfixj.CharsetSupport;

import static org.junit.Assert.assertEquals;

/**
 * Research-only timing smoke test for ordinary DATA field round trips.
 * Timing is informational, not a CI pass/fail threshold.
 */
public class OrdinaryMessageTimingTest {
    @Test
    public void timeOrdinaryDataFieldParsing() throws Exception {
        String previous = CharsetSupport.getCharset();
        try {
            CharsetSupport.setCharset("ISO-8859-1");
            DataDictionary dictionary = DataDictionaryTest.getDictionary();
            String payload = "Sample application data";
            Message message = new Message();
            message.getHeader().setString(8, "FIX.4.4");
            message.getHeader().setString(35, "A");
            message.setInt(98, 0);
            message.setInt(108, 30);
            message.setInt(95, payload.length());
            message.setString(96, payload);
            String serialized = message.toString();
            ValidationSettings settings = new ValidationSettings();
            for (int round = -2; round < 5; round++) {
                long start = System.nanoTime();
                for (int i = 0; i < 10000; i++) {
                    Message parsed = new Message(serialized, dictionary, settings, false);
                    assertEquals(payload, parsed.getString(96));
                }
                long elapsed = System.nanoTime() - start;
                if (round >= 0) {
                    System.out.println("ordinary-data round " + round
                            + ": " + (elapsed / 10000.0) + " ns/message");
                }
            }
        } finally {
            CharsetSupport.setCharset(previous);
        }
    }
}
