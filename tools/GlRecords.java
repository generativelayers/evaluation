import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;

import gl.KernelStores;
import gl.adapter.DirectAdapter;
import gl.adapter.astra.AstraAdapter;
import gl.model.Candidate;
import gl.model.Decision;

/**
 * Starts the agents, and at the end writes what gl.explain says about every answer.
 * The agents and GL are not changed: GL normally makes this same DirectAdapter itself, here we make it so we can read it.
 *
 * java -Dgl.records=FILE [-Dgl.stop=FILE] GlRecords CLASS ARGUMENTS
 */
public class GlRecords {
    public static void main(String[] args) throws Exception {
        KernelStores stores = KernelStores.inMemory();
        DirectAdapter gl = new DirectAdapter(stores);
        AstraAdapter.install(gl);
        Runtime.getRuntime().addShutdownHook(new Thread(() -> write(stores, gl)));
        if (System.getProperty("gl.stop") != null) {
            Thread watch = new Thread(() -> exitWhenAsked(new File(System.getProperty("gl.stop"))));
            watch.setDaemon(true);
            watch.start();
        }
        Class.forName(args[0]).getMethod("main", String[].class).invoke(null, (Object) Arrays.copyOfRange(args, 1, args.length));
    }

    private static void exitWhenAsked(File stop) {
        try {
            while (!stop.exists()) Thread.sleep(50);
        } catch (InterruptedException e) {
            return;
        }
        System.exit(0);
    }

    /** One line for each answer: the candidate, its trace and its decisions, with a tab between them. */
    private static void write(KernelStores stores, DirectAdapter gl) {
        List<Candidate> candidates = new ArrayList<>(stores.candidates().all());
        candidates.sort(Comparator.comparing(Candidate::createdAt));
        List<String> lines = new ArrayList<>();
        for (Candidate c : candidates) {
            StringBuilder line = new StringBuilder(gl.explain(c.candidateId()).replace('\t', ' '));
            stores.results().get(c.sourceResultId()).ifPresent(r -> {
                line.append('\t').append(gl.explain(r.traceId()).replace('\t', ' '));
                stores.blobs().get(r.promptBlobId()).ifPresent(b -> line.append("\ttype=question;timestamp=").append(b.createdAt()));
            });
            for (Decision d : stores.decisions().forCandidate(c.candidateId())) {
                line.append('\t').append(gl.explain(d.decisionId()).replace('\t', ' '));
            }
            lines.add(line.toString());
        }
        try {
            Files.write(Path.of(System.getProperty("gl.records")), lines);
        } catch (Exception e) {
            System.err.println("[GlRecords] " + e);
        }
    }
}
