package gl.provider; // to reach the methods of GL's own providers

import java.io.File;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import javax.net.ssl.SSLSession;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import gl.KernelPorts;
import gl.adapter.DirectAdapter;
import gl.model.Blob;
import gl.model.ProviderOutput;
import gl.model.ResourceRequest;

/**
 * GL's own time and memory for each answer, with the saved questions and answers. The LLM is not asked again.
 * Only the sending is left out: Saved does the same steps as AbstractHttpProvider.generate, with GL's own methods.
 *
 * java GlCost first|time|memory ANSWERS.json
 */
public class GlCost {
    private static String saved; // the saved answer that comes instead of the LLM
    private static String asked; // the question that GL would send

    record Saved(AbstractHttpProvider provider) implements KernelPorts.GenerativeProvider {
        public ProviderOutput generate(ResourceRequest request, Blob blob) throws Exception {
            provider.validateConfig();
            AbstractHttpProvider.RequestData data = provider.buildRequest(
                    provider.buildSystemInstruction(provider.buildJsonSchema(request)), "Input: " + request.prompt() + "\nJSON Response:");
            asked = data.body();
            HttpResponse<String> response = new Response(data.request(), saved);
            provider.checkResponse(response);
            return provider.buildOutput(provider.stripMarkdownFences(provider.extractResponseText(response.body())), data.body(), response);
        }
    }

    record Response(HttpRequest request, String body) implements HttpResponse<String> {
        public int statusCode() { return 200; }
        public Optional<HttpResponse<String>> previousResponse() { return Optional.empty(); }
        public HttpHeaders headers() { return HttpHeaders.of(Map.of(), (a, b) -> true); }
        public Optional<SSLSession> sslSession() { return Optional.empty(); }
        public URI uri() { return request.uri(); }
        public HttpClient.Version version() { return HttpClient.Version.HTTP_1_1; }
    }

    record Answer(String provider, String model, String config, String prompt, String context, String fields, String request, String response) {
        /** New text objects, as in a real run. */
        Answer copy() {
            return new Answer(provider, model, config, copy(prompt), copy(context), fields, request, copy(response));
        }

        static String copy(String text) { return new String(text.toCharArray()); }
    }

    private DirectAdapter gl;
    private String bid;

    private GlCost(Answer a) {
        gl = new DirectAdapter();
        bid = gl.bind("agent", "saved-" + a.provider, a.model, a.config);
        if (bid.startsWith("ERROR:")) throw new IllegalStateException(bid);
    }

    /** What an agent does with GL for one answer. */
    private String use(Answer a) {
        saved = a.response;
        String cid = gl.candidate(gl.call(bid, "goal", "llm.answer", "ANSWER", a.prompt, a.fields, a.context));
        String last = gl.decide(cid);
        for (String field : a.fields.split(",")) last = gl.get(cid, field);
        gl.accept(cid, "admissible output", "agent");
        return last;
    }

    private static long usedMemory() throws InterruptedException {
        for (int i = 0; i < 4; i++) {
            System.gc();
            Thread.sleep(100);
        }
        return Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory();
    }

    public static void main(String[] args) throws Exception {
        List<Answer> answers = new java.util.ArrayList<>();
        for (JsonNode n : new ObjectMapper().readTree(new File(args[1]))) {
            answers.add(new Answer(n.get("provider").asText(), n.get("model").asText(), n.get("config").asText(), n.get("prompt").asText(),
                    n.get("context").asText(), n.get("fields").asText(), n.get("request").asText(), n.get("response").asText()));
        }
        ProviderRegistry.register("saved-openai", c -> new Saved(new ChatCompletionsProvider(c.with("provider", "openai"))));
        ProviderRegistry.register("saved-gemini", c -> new Saved(new GeminiProvider(c.with("provider", "gemini"))));

        if (args[0].equals("first")) { // the first answer in a new Java program
            GlCost cost = new GlCost(answers.get(0));
            Answer a = answers.get(0).copy();
            long start = System.nanoTime();
            cost.use(a);
            System.out.println("RESULT " + (System.nanoTime() - start) / 1000.0);
        } else if (args[0].equals("time")) { // the later answers: the middle value, after a warm-up
            int n = 20000;
            long[] times = new long[n];
            GlCost cost = null;
            for (int i = 0; i < 2 * n; i++) {
                if (i % 10 == 0) cost = new GlCost(answers.get(0)); // a game has only a few answers
                Answer a = answers.get(i % answers.size()).copy();
                long start = System.nanoTime();
                cost.use(a);
                if (i >= n) times[i - n] = System.nanoTime() - start;
            }
            Arrays.sort(times);
            System.out.println("RESULT " + times[n / 2] / 1000.0);
        } else { // the bytes that GL still keeps after each answer
            int n = Math.max(1, 5000 / answers.size()) * answers.size();
            GlCost cost = new GlCost(answers.get(0));
            for (Answer a : answers) {
                cost.use(a.copy());
                if (!asked.equals(a.request)) throw new IllegalStateException("Not the saved question: " + asked);
            }
            saved = asked = null;
            long before = usedMemory();
            for (int i = 0; i < n; i++) cost.use(answers.get(i % answers.size()).copy());
            saved = asked = null;
            System.out.println("RESULT " + (usedMemory() - before) / (double) n);
            if (!cost.gl.knowledge("agent").isEmpty()) return; // keeps GL in memory until here
        }
    }
}
