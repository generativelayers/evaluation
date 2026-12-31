import astra.core.Module;
import astra.langchain4j.Template;

public class Question extends Module {
    @TERM public String text(Template template) { return template.toMessage(agent); }
}
