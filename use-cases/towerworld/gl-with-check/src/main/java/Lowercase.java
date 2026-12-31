import astra.core.Module;

public class Lowercase extends Module {
    @TERM public String lower(String text) { return text.toLowerCase(); }
}
