import astra.core.Module;
import astra.term.ListTerm;
import astra.term.Primitive;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * GL runtime config + blocks-world symbolic validator (Pattern 2 + Pattern 6)
 * for Towerworld plans.
 */
public class TowerPlanHelper extends Module {
    private static final ObjectMapper MAPPER = new ObjectMapper();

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
    public String lower(String text) {
        return text == null ? "" : text.toLowerCase(Locale.ROOT);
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
    public String targetCsv() {
        String explicit = propOrEnv("tower.target", "TOWER_TARGET", "");
        if (!explicit.isEmpty()) {
            return explicit.toLowerCase(Locale.ROOT);
        }
        int n = 3;
        try {
            n = Integer.parseInt(propOrEnv("tower.blocks", "TOWER_BLOCKS", "3"));
        } catch (NumberFormatException ignored) {}
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) {
            if (i > 0) sb.append(",");
            sb.append((char) ('a' + i));
        }
        return sb.toString();
    }

    @TERM
    public String triggerBlock() {
        int n = 3;
        try {
            n = Integer.parseInt(propOrEnv("tower.blocks", "TOWER_BLOCKS", "3"));
        } catch (NumberFormatException ignored) {}
        return String.valueOf((char) ('a' + Math.max(1, n) - 1));
    }

    @TERM
    public ListTerm targetList() {
        ListTerm list = new ListTerm();
        for (String s : targetCsv().split(",")) {
            String trimmed = s.trim();
            if (!trimmed.isEmpty()) {
                list.add(Primitive.newPrimitive(trimmed));
            }
        }
        return list;
    }

    @TERM
    public String targetPromptText(String csv) {
        StringBuilder sb = new StringBuilder("[");
        String[] parts = csv.split(",");
        for (int i = 0; i < parts.length; i++) {
            if (i > 0) sb.append(", ");
            sb.append("\"").append(parts[i].trim()).append("\"");
        }
        sb.append("]");
        return sb.toString();
    }

    /**
     * Extract canonical JSON array of actions from __response_body (preserving quotes
     * stripped from nested structures by GL's flat validator) or fall back to actionsField.
     */
    @TERM
    public String extractActionsJson(String respBody, String actionsField) {
        String content = null;
        if (respBody != null && !respBody.isBlank() && !respBody.startsWith("ERROR:")) {
            try {
                JsonNode root = MAPPER.readTree(respBody);
                JsonNode choices = root.path("choices");
                if (choices.isArray() && choices.size() > 0) {
                    content = choices.get(0).path("message").path("content").asText("");
                }
            } catch (Exception ignored) {}
        }

        if (content != null && !content.isBlank()) {
            String stripped = stripFences(content);
            String arr = tryExtractArray(stripped);
            if (arr != null) return arr;
        }

        if (actionsField != null && !actionsField.isBlank() && !actionsField.startsWith("ERROR:")) {
            String arr = tryExtractArray(stripFences(actionsField));
            if (arr != null) return arr;
        }
        return "ERROR:unable_to_parse_actions";
    }

    private static String stripFences(String text) {
        String s = text.trim();
        Matcher m = Pattern.compile("```(?:json)?\\s*([\\s\\S]*?)```", Pattern.CASE_INSENSITIVE).matcher(s);
        if (m.find()) {
            return m.group(1).trim();
        }
        return s;
    }

    private static String tryExtractArray(String text) {
        try {
            JsonNode n = MAPPER.readTree(text);
            if (n.isArray()) {
                return MAPPER.writeValueAsString(n);
            }
            if (n.isObject() && n.has("actions") && n.get("actions").isArray()) {
                return MAPPER.writeValueAsString(n.get("actions"));
            }
        } catch (Exception ignored) {}
        int start = text.indexOf('[');
        int end = text.lastIndexOf(']');
        if (start >= 0 && end > start) {
            try {
                JsonNode arr = MAPPER.readTree(text.substring(start, end + 1));
                if (arr.isArray()) {
                    return MAPPER.writeValueAsString(arr);
                }
            } catch (Exception ignored) {}
        }
        return null;
    }

    /**
     * Pattern 2 (allowed actions & known blocks) + Pattern 6 (belief-state preconditions
     * & target tower consistency) simulator. Returns "OK" or "ERROR:<reason>".
     */
    @TERM
    public String validatePlan(String actionsJson, String stateFacts, String targetCsv) {
        if (actionsJson == null || actionsJson.startsWith("ERROR:")) {
            return actionsJson == null ? "ERROR:missing_actions" : actionsJson;
        }

        JsonNode steps;
        try {
            steps = MAPPER.readTree(actionsJson);
        } catch (Exception e) {
            return "ERROR:invalid_actions_json:" + e.getMessage();
        }
        if (!steps.isArray() || steps.size() == 0) {
            return "ERROR:Pattern2 empty_action_list";
        }

        Set<String> blocks = new LinkedHashSet<>();
        Map<String, String> onMap = new HashMap<>();
        String held = null;

        if (stateFacts != null) {
            for (String fact : stateFacts.split(";")) {
                String[] parts = fact.trim().split(":");
                if (parts.length == 3 && "on".equals(parts[0])) {
                    String b = parts[1].trim().toLowerCase(Locale.ROOT);
                    String sup = parts[2].trim().toLowerCase(Locale.ROOT);
                    blocks.add(b);
                    if (!"table".equals(sup)) blocks.add(sup);
                    onMap.put(b, sup);
                } else if (parts.length == 2 && "holding".equals(parts[0])) {
                    String b = parts[1].trim().toLowerCase(Locale.ROOT);
                    blocks.add(b);
                    held = b;
                }
            }
        }

        List<String> target = new ArrayList<>();
        if (targetCsv != null) {
            for (String s : targetCsv.split(",")) {
                String t = s.trim().toLowerCase(Locale.ROOT);
                if (!t.isEmpty()) {
                    target.add(t);
                    blocks.add(t);
                }
            }
        }

        for (int i = 0; i < steps.size(); i++) {
            JsonNode step = steps.get(i);
            if (!step.isObject()) {
                return "ERROR:Pattern2 step_" + i + "_not_object";
            }
            String action = step.path("action").asText("").trim().toLowerCase(Locale.ROOT);
            JsonNode args = step.path("args");
            if (!args.isArray()) {
                return "ERROR:Pattern2 step_" + i + "_missing_args";
            }

            if ("pickup".equals(action)) {
                if (args.size() != 1) {
                    return "ERROR:Pattern2 step_" + i + "_pickup_arity";
                }
                String blk = args.get(0).asText("").trim().toLowerCase(Locale.ROOT);
                if (!blocks.contains(blk)) {
                    return "ERROR:Pattern2 unknown_block:" + blk;
                }
                if (held != null) {
                    return "ERROR:Pattern6 step_" + i + "_gripper_not_empty_holding:" + held;
                }
                if (!isClear(blk, onMap)) {
                    return "ERROR:Pattern6 step_" + i + "_block_not_clear:" + blk;
                }
                onMap.remove(blk);
                held = blk;
            } else if ("putdown".equals(action)) {
                if (args.size() != 2) {
                    return "ERROR:Pattern2 step_" + i + "_putdown_arity";
                }
                String blk = args.get(0).asText("").trim().toLowerCase(Locale.ROOT);
                String dest = args.get(1).asText("").trim().toLowerCase(Locale.ROOT);
                if (!blocks.contains(blk)) {
                    return "ERROR:Pattern2 unknown_block:" + blk;
                }
                if (!"table".equals(dest) && !blocks.contains(dest)) {
                    return "ERROR:Pattern2 unknown_destination:" + dest;
                }
                if (!blk.equals(held)) {
                    return "ERROR:Pattern6 step_" + i + "_not_holding:" + blk;
                }
                if (!"table".equals(dest)) {
                    if (dest.equals(blk)) {
                        return "ERROR:Pattern6 step_" + i + "_self_stack:" + blk;
                    }
                    if (!isClear(dest, onMap)) {
                        return "ERROR:Pattern6 step_" + i + "_dest_not_clear:" + dest;
                    }
                }
                onMap.put(blk, dest);
                held = null;
            } else {
                return "ERROR:Pattern2 unknown_action:" + action;
            }
        }

        if (held != null) {
            return "ERROR:Pattern6 final_state_still_holding:" + held;
        }
        if (target.isEmpty() || !"table".equals(onMap.get(target.get(0)))) {
            return "ERROR:Pattern6 final_goal_base_not_on_table";
        }
        for (int i = 1; i < target.size(); i++) {
            String expectedBelow = target.get(i - 1);
            String actualBelow = onMap.get(target.get(i));
            if (!expectedBelow.equals(actualBelow)) {
                return "ERROR:Pattern6 final_goal_mismatch_" + target.get(i) + "_on_" + actualBelow;
            }
        }
        return "OK";
    }

    private static boolean isClear(String block, Map<String, String> onMap) {
        for (String support : onMap.values()) {
            if (block.equals(support)) {
                return false;
            }
        }
        return true;
    }
}
