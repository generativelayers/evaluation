import astra.core.Module;

/**
 * Runtime configuration and safe primitive parsing helpers for GL evaluation agents.
 * Reads optional -Dgl.endpoint / GL_ENDPOINT and -Dgl.model / GL_MODEL overrides so
 * proxy logging and fault injection work without hardcoding URLs in ASTRA programs.
 */
public class GLHelper extends Module {

    private static String propOrEnv(String prop, String envName, String fallback) {
        String p = System.getProperty(prop);
        if (p != null && !p.isBlank()) {
            return p.trim();
        }
        String e = System.getenv(envName);
        if (e != null && !e.isBlank()) {
            return e.trim();
        }
        return fallback;
    }

    @TERM
    public String modelName(String fallback) {
        return propOrEnv("gl.model", "GL_MODEL", fallback);
    }

    @TERM
    public String bindConfig(String baseConfig) {
        StringBuilder sb = new StringBuilder(baseConfig == null ? "" : baseConfig.trim());
        String endpoint = propOrEnv("gl.endpoint", "GL_ENDPOINT", "");
        if (!endpoint.isEmpty()) {
            if (sb.length() > 0) sb.append(",");
            sb.append("endpoint=").append(endpoint);
        }
        String temp = propOrEnv("gl.temperature", "GL_TEMPERATURE", "");
        if (!temp.isEmpty() && !sb.toString().contains("temperature=")) {
            if (sb.length() > 0) sb.append(",");
            sb.append("temperature=").append(temp);
        }
        return sb.toString();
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

    @TERM
    public String upperTrim(String text) {
        return text == null ? "" : text.trim().toUpperCase();
    }
}
