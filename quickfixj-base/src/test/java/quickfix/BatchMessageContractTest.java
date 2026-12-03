package quickfix;

import org.junit.Test;
import org.quickfixj.CharsetSupport;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;

public class BatchMessageContractTest {
    @Test
    public void dataFieldRoundTripInSupportedCharsets() throws Exception {
        final String originalCharset = CharsetSupport.getCharset();
        try {
            final DataDictionary dictionary = DataDictionaryTest.getDictionary();
            for (String charset : new String[]{"ISO-8859-1", "UTF-8"}) {
                CharsetSupport.setCharset(charset);
                String data = "A\001é";
                Message message = new Message();
                message.getHeader().setString(8, "FIX.4.4");
                message.getHeader().setString(35, "A");
                message.setInt(98, 0);
                message.setInt(108, 30);
                message.setInt(95, data.getBytes(CharsetSupport.getCharsetInstance()).length);
                message.setString(96, data);
                Message parsed = new Message(message.toString(), dictionary, new ValidationSettings(), false);
                assertEquals(data, parsed.getString(96));
            }
        } finally {
            CharsetSupport.setCharset(originalCharset);
        }
    }

    @Test
    public void utcDateOnlyUsesDateFormatValidation() throws Exception {
        DataDictionary dictionary = DataDictionaryTest.getDictionary();
        Message message = new Message();
        message.getHeader().setString(35, "W");
        message.setString(55, "QFJ");
        Group entry = new Group(268, 269);
        entry.setChar(269, '0');
        entry.setString(272, "20261203");
        message.addGroup(entry);
        dictionary.validate(message, true, new ValidationSettings());

        entry.setString(272, "2026-12-03");
        message.replaceGroup(1, entry);
        assertThrows(IncorrectDataFormat.class,
                () -> dictionary.validate(message, true, new ValidationSettings()));
    }
}
