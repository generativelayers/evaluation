package astra.langchain4j;

import astra.core.ActionParam;
import astra.core.Module;
import astra.term.Funct;
import astra.term.ListTerm;
import astra.term.Primitive;
import astra.term.Term;
import dev.langchain4j.model.openai.OpenAiChatModel;

/**
 * Stands in for the astra-langchain4j module of the same name during a comparison, so that
 * the unmodified original asks the local server of tools/compare.py instead of OpenAI.
 */
public class OpenAI extends Module {
    private OpenAiChatModel model;

    @ACTION
    public boolean loadApiKeyFromFile(String file) {
        return true; // the key is held by tools/compare.py
    }

    @ACTION
    public boolean initialize() {
        return initialize(new ListTerm());
    }

    @ACTION
    public boolean initialize(ListTerm params) {
        OpenAiChatModel.OpenAiChatModelBuilder builder = OpenAiChatModel.builder()
                .baseUrl(System.getProperty("openai.baseUrl")).apiKey("local").modelName("gpt-4o-mini");
        for (Term term : params) {
            Funct param = (Funct) term;
            if (param.functor().equals("temperature")) {
                builder.temperature(Double.parseDouble(((Primitive<?>) param.termAt(0)).value().toString()));
            }
        }
        model = builder.build();
        return true;
    }

    @ACTION
    public boolean chat(Template template, ActionParam<String> reply) {
        reply.set(model.chat(template.toMessage(agent)));
        return true;
    }
}
