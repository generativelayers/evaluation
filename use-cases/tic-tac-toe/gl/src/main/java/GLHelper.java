import astra.core.Module;

/** Reads the address of the LLM service, if compare.py sets one, and the coordinates that the LLM returns. */
public class GLHelper extends Module {

    @TERM
    public String bindConfig(String config) {
        String endpoint = System.getProperty("gl.endpoint", "");
        return endpoint.isEmpty() ? config : config + ",endpoint=" + endpoint;
    }

    @TERM
    public int parseCoord(String text) {
        if (text == null) {
            return -999;
        }
        String s = text.trim();
        if (s.isEmpty() || s.startsWith("ERROR:")) {
            return -999;
        }
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            return -999;
        }
    }
}
