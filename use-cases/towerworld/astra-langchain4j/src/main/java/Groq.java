import astra.core.ActionParam;
import astra.core.Module;
import astra.langchain4j.Template;
import dev.langchain4j.model.openai.OpenAiChatModel;

/** The OpenAI module of astra-langchain4j, for Groq. The key is read from GROQ_API_KEY. */
public class Groq extends Module {
    private OpenAiChatModel model;

    @ACTION
    public boolean initialize(double temperature) {
        model = OpenAiChatModel.builder()
                .baseUrl(System.getProperty("groq.baseUrl", "https://api.groq.com/openai/v1"))
                .apiKey(System.getenv("GROQ_API_KEY"))
                .modelName("openai/gpt-oss-120b")
                .temperature(temperature)
                .build();
        return true;
    }

    @ACTION
    public boolean chat(Template template, ActionParam<String> reply) {
        reply.set(model.chat(template.toMessage(agent)));
        return true;
    }
}
