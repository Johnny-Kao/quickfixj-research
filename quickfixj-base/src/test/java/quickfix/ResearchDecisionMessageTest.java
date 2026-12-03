package quickfix;

import org.junit.Test;
import org.quickfixj.CharsetSupport;

import java.util.Arrays;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

public class ResearchDecisionMessageTest {
    @Test
    public void clonePreservesOriginalMarketDataAcrossRoundTrip() throws Exception {
        DataDictionary dictionary = DataDictionaryTest.getDictionary();
        Message original = new Message();
        original.getHeader().setString(8, "FIX.4.4");
        original.getHeader().setString(35, "W");
        original.setString(55, "QFJ");
        Group bid = new Group(268, 269);
        bid.setChar(269, '0');
        bid.setString(270, "100.25");
        original.addGroup(bid);
        Message copy = (Message) original.clone();
        Group offer = new Group(268, 269);
        offer.setChar(269, '1');
        offer.setString(270, "100.50");
        copy.addGroup(offer);

        ValidationSettings settings = new ValidationSettings();
        Message first = new Message(original.toString(), dictionary, settings, false);
        Message second = new Message(copy.toString(), dictionary, settings, false);
        assertEquals(1, first.getInt(268));
        assertEquals(1, first.getGroupCount(268));
        assertEquals(2, second.getInt(268));
        assertEquals(2, second.getGroupCount(268));
        assertEquals(1, original.getInt(268));
        assertEquals(2, copy.getInt(268));
        dictionary.validate(first, true, settings);
        dictionary.validate(second, true, settings);
    }

    @Test
    public void ordinaryDataRoundTripsAndTiming() throws Exception {
        String previous = CharsetSupport.getCharset();
        try {
            DataDictionary dictionary = DataDictionaryTest.getDictionary();
            ValidationSettings settings = new ValidationSettings();
            for (String charset : new String[]{"ISO-8859-1", "US-ASCII", "UTF-8"}) {
                CharsetSupport.setCharset(charset);
                for (int repetitions : new int[]{1, 8, 32}) {
                    StringBuilder builder = new StringBuilder();
                    for (int i = 0; i < repetitions; i++) {
                        if (i > 0) {
                            builder.append('\001');
                        }
                        builder.append(charset.equals("UTF-8") ? "Market data é" : "Market data");
                    }
                    String data = builder.toString();
                    Message message = new Message();
                    message.getHeader().setString(8, "FIX.4.4");
                    message.getHeader().setString(35, "A");
                    message.setInt(98, 0);
                    message.setInt(108, 30);
                    message.setInt(95, data.getBytes(CharsetSupport.getCharsetInstance()).length);
                    message.setString(96, data);
                    String serialized = message.toString();
                    double[] samples = new double[7];
                    for (int round = -3; round < samples.length; round++) {
                        long start = System.nanoTime();
                        for (int i = 0; i < 10000; i++) {
                            Message parsed = new Message(serialized, dictionary, settings, false);
                            assertEquals(data, parsed.getString(96));
                        }
                        if (round >= 0) {
                            samples[round] = (System.nanoTime() - start) / 10000.0;
                        }
                    }
                    Arrays.sort(samples);
                    assertTrue(samples[3] > 0);
                    System.out.printf(java.util.Locale.ROOT,
                            "DATA_TIMING charset=%s bytes=%d median_ns=%.2f samples=%s%n",
                            charset, data.getBytes(CharsetSupport.getCharsetInstance()).length,
                            samples[3], Arrays.toString(samples));
                }
            }
        } finally {
            CharsetSupport.setCharset(previous);
        }
    }
}
