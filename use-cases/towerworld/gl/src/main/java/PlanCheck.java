import astra.core.Module;
import astra.langchain4j.CompositeTemplate;
import astra.term.ListTerm;
import astra.term.Primitive;
import astra.term.Term;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.util.HashMap;
import java.util.Map;

/** Checks a generated tower plan by simulating it, and reads the model settings used for the runs. */
public class PlanCheck extends Module {
    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final String TABLE = "table";
    private static final String GRIPPER = "gripper";

    /**
     * Returns "" when every action is possible and the plan builds the tower,
     * otherwise the first problem. State is "block>support;..." from the agent's beliefs.
     */
    @TERM
    public String check(String response, String state, ListTerm tower) {
        Map<String, String> on = new HashMap<>();
        for (String fact : state.toLowerCase().split(";")) {
            String[] pair = fact.split(">");
            if (pair.length == 2) on.put(pair[0], pair[1]);
        }

        JsonNode plan;
        try {
            plan = MAPPER.readTree(actions(response));
        } catch (Exception e) {
            return "the answer is not a list of actions";
        }
        if (!plan.isArray()) return "the answer is not a list of actions";

        for (JsonNode step : plan) {
            String action = step.path("action").asText();
            String block = step.path("args").path(0).asText().toLowerCase();
            String target = step.path("args").path(1).asText().toLowerCase();

            if (!on.containsKey(block)) return "unknown block in " + step;
            if (action.equals("pickup")) {
                if (on.containsValue(GRIPPER)) return "the gripper is not empty for " + step;
                if (on.containsValue(block)) return "the block is covered in " + step;
                on.put(block, GRIPPER);
            } else if (action.equals("putdown")) {
                if (!GRIPPER.equals(on.get(block))) return "the block is not held in " + step;
                boolean free = target.equals(TABLE)
                        || (on.containsKey(target) && !target.equals(block) && !on.containsValue(target));
                if (!free) return "the target is not free in " + step;
                on.put(block, target);
            } else {
                return "unknown action in " + step;
            }
        }

        String below = TABLE;
        for (Term term : tower) {
            String block = ((Primitive<?>) term).value().toString().toLowerCase();
            if (!below.equals(on.get(block))) return "the plan does not build the tower";
            below = block;
        }
        return on.containsValue(GRIPPER) ? "a block is still held" : "";
    }

    /** The generated list of actions as JSON, or "" when there is none. */
    @TERM
    public String actions(String response) {
        try {
            String content = MAPPER.readTree(response).at("/choices/0/message/content").asText()
                    .replaceAll("```(json)?", "");
            JsonNode answer = MAPPER.readTree(content);
            return (answer.isArray() ? answer : answer.path("actions")).toString();
        } catch (Exception e) {
            return "";
        }
    }

    @TERM
    public String message(CompositeTemplate template) {
        return template.toMessage(agent);
    }

    @TERM
    public String modelName(String fallback) {
        return System.getProperty("gl.model", fallback);
    }

    @TERM
    public String bindConfig(String config) {
        String endpoint = System.getProperty("gl.endpoint", "");
        return endpoint.isEmpty() ? config : config + ",endpoint=" + endpoint;
    }
}
