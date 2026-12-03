package quickfix;

import org.junit.Test;
import org.quickfixj.CharsetSupport;
import java.util.Arrays;
import static org.junit.Assert.assertEquals;

public class ResearchDataTimingComparisonTest {
    @Test
    public void compareValidDataRoundTrips() throws Exception {
        String previous = CharsetSupport.getCharset();
        try {
            DataDictionary dictionary = DataDictionaryTest.getDictionary();
            for (String charset : new String[]{"ISO-8859-1", "UTF-8"}) {
                CharsetSupport.setCharset(charset);
                for (String payload : new String[]{"Sample application data", "Sample application data\001part two é", ordinaryData(128), ordinaryData(512)}) {
                    Message message = new Message();
                    message.getHeader().setString(8, "FIX.4.4");
                    message.getHeader().setString(35, "A");
                    message.setInt(98, 0);
                    message.setInt(108, 30);
                    message.setInt(95, payload.getBytes(CharsetSupport.getCharsetInstance()).length);
                    message.setString(96, payload);
                    String serialized = message.toString();
                    ValidationSettings settings = new ValidationSettings();
                    double[] times = new double[7];
                    for (int round = -8; round < times.length; round++) {
                        long start = System.nanoTime();
                        for (int i = 0; i < 25000; i++) {
                            Message parsed = new Message(serialized, dictionary, settings, false);
                            assertEquals(payload, parsed.getString(96));
                        }
                        double elapsed = (System.nanoTime() - start) / 25000.0;
                        if (round >= 0) times[round] = elapsed;
                    }
                    Arrays.sort(times);
                    System.out.println("DATA_COMPARISON " + charset + " chars=" + payload.length()
                            + " median_ns=" + times[times.length / 2] + " rounds=" + Arrays.toString(times));
                }
            }
        } finally {
            CharsetSupport.setCharset(previous);
        }
    }

    private static String ordinaryData(int size) {
        StringBuilder result = new StringBuilder(size);
        String text = "Application reference and transaction description ";
        while (result.length() < size) {
            result.append(text);
        }
        result.setLength(size);
        result.setCharAt(size / 2, '\001');
        result.setCharAt(size - 1, 'é');
        return result.toString();
    }

    @Test
    public void compareOrdinaryOrderRoundTrips() throws Exception {
        String previous = CharsetSupport.getCharset();
        try {
            DataDictionary dictionary = DataDictionaryTest.getDictionary();
            for (String charset : new String[]{"ISO-8859-1", "UTF-8"}) {
                CharsetSupport.setCharset(charset);
                Message message = new Message();
                message.getHeader().setString(8, "FIX.4.4");
                message.getHeader().setString(35, "D");
                message.setString(11, "ORDER-10001");
                message.setString(55, "EXAMPLE");
                message.setChar(54, '1');
                message.setInt(38, 100);
                message.setChar(40, '2');
                message.setString(44, "101.25");
                message.setString(60, "20261203-12:00:00");
                String serialized = message.toString();
                ValidationSettings settings = new ValidationSettings();
                double[] times = new double[7];
                for (int round = -8; round < times.length; round++) {
                    long start = System.nanoTime();
                    for (int i = 0; i < 25000; i++) {
                        Message parsed = new Message(serialized, dictionary, settings, false);
                        assertEquals("ORDER-10001", parsed.getString(11));
                    }
                    double elapsed = (System.nanoTime() - start) / 25000.0;
                    if (round >= 0) times[round] = elapsed;
                }
                Arrays.sort(times);
                System.out.println("ORDER_COMPARISON " + charset + " median_ns="
                        + times[times.length / 2] + " rounds=" + Arrays.toString(times));
            }
        } finally {
            CharsetSupport.setCharset(previous);
        }
    }
}
