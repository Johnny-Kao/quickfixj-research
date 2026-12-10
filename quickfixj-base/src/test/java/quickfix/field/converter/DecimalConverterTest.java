package quickfix.field.converter;

import org.junit.Test;

import java.math.BigDecimal;

import static org.junit.Assert.assertEquals;

public class DecimalConverterTest {
    @Test
    public void testUnpaddedConversionPreservesFractionalScale() throws Exception {
        BigDecimal value = new BigDecimal("123.4500");
        String converted = DecimalConverter.convert(value);
        assertEquals("123.4500", converted);
        assertEquals(value, DecimalConverter.convert(converted));
        assertEquals("0.00100", DecimalConverter.convert(new BigDecimal("0.00100")));
    }
}
