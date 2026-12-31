import java.awt.Component;
import java.awt.Container;
import java.awt.Frame;
import java.lang.reflect.Field;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import javax.swing.JButton;
import javax.swing.SwingUtilities;

import astra.core.Agent;
import edu.stanford.robotics.trTower.virtualWorld.VirtualWorld;
import edu.stanford.robotics.trTower.virtualWorld.VirtualWorldSensor;

/**
 * External evaluation launcher for EIS Towerworld ASTRA projects.
 * Keeps target use-case sources unmodified while automating block creation,
 * optionally hiding the Swing window, and emitting the final VirtualWorld state.
 */
public class TowerHarness {
    private static volatile VirtualWorld virtualWorld;
    private static volatile boolean statePrinted = false;

    private static JButton findButton(Container root, String text) {
        for (Component c : root.getComponents()) {
            if (c instanceof JButton) {
                JButton b = (JButton) c;
                if (text.equals(b.getText())) {
                    return b;
                }
            }
            if (c instanceof Container) {
                JButton found = findButton((Container) c, text);
                if (found != null) {
                    return found;
                }
            }
        }
        return null;
    }

    private static String toJsonString(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    private static synchronized void printFinalState() {
        if (statePrinted || virtualWorld == null) {
            return;
        }
        statePrinted = true;
        try {
            VirtualWorldSensor sensor = virtualWorld.getVirtualWorldSensor();
            List<String> ids = sensor.getExistingBlockIds();
            Map<String, String> onMap = new TreeMap<>();
            String held = null;
            for (String b : ids) {
                if (sensor.isHolding(b)) {
                    held = b.toLowerCase();
                    continue;
                }
                String support = "table";
                for (String other : ids) {
                    if (!b.equals(other) && sensor.isOn(b, other)) {
                        support = other.toLowerCase();
                        break;
                    }
                }
                onMap.put(b.toLowerCase(), support);
            }
            StringBuilder sb = new StringBuilder();
            sb.append("[EVAL_FINAL_STATE] {\"blocks\":[");
            for (int i = 0; i < ids.size(); i++) {
                if (i > 0) sb.append(",");
                sb.append(toJsonString(ids.get(i).toLowerCase()));
            }
            sb.append("],\"on\":{");
            int k = 0;
            for (Map.Entry<String, String> e : onMap.entrySet()) {
                if (k++ > 0) sb.append(",");
                sb.append(toJsonString(e.getKey())).append(":").append(toJsonString(e.getValue()));
            }
            sb.append("},\"holding\":").append(held == null ? "null" : toJsonString(held)).append("}");
            System.out.println(sb.toString());
            System.out.flush();
        } catch (Exception e) {
            System.err.println("[TowerHarness] Failed to read final VirtualWorld state: " + e.getMessage());
        }
    }

    public static void main(String[] args) throws Exception {
        int blockCount = Integer.parseInt(System.getProperty("tower.blocks", "3"));
        boolean hideGui = Boolean.parseBoolean(System.getProperty("tower.hideGui", "true"));
        long timeoutMs = Long.parseLong(System.getProperty("tower.timeoutMs", "45000"));

        Runtime.getRuntime().addShutdownHook(new Thread(TowerHarness::printFinalState, "tower-state-hook"));

        Thread mainThread = new Thread(() -> Main.main(args), "astra-main");
        mainThread.start();

        Frame towerFrame = null;
        JButton newBlockBtn = null;
        for (int i = 0; i < 80 && newBlockBtn == null; i++) {
            Thread.sleep(250);
            for (Frame f : Frame.getFrames()) {
                if (f.isDisplayable() && "Tower Environment".equals(f.getTitle())) {
                    towerFrame = f;
                    newBlockBtn = findButton(f, "New Block");
                    if (newBlockBtn != null) {
                        break;
                    }
                }
            }
        }
        if (towerFrame == null || newBlockBtn == null) {
            System.err.println("[TowerHarness] Timed out waiting for Tower Environment GUI.");
            System.exit(2);
        }

        Field vwField = towerFrame.getClass().getDeclaredField("virtualWorld");
        vwField.setAccessible(true);
        virtualWorld = (VirtualWorld) vwField.get(towerFrame);

        if (hideGui) {
            final Frame frameRef = towerFrame;
            SwingUtilities.invokeAndWait(() -> frameRef.setVisible(false));
        }

        final JButton btn = newBlockBtn;
        for (int i = 0; i < blockCount; i++) {
            Thread.sleep(350);
            SwingUtilities.invokeAndWait(btn::doClick);
        }

        // Wait for blocks to materialize and agent to adopt/finish its task
        Thread.sleep(1500);
        long deadline = System.currentTimeMillis() + timeoutMs;
        int idlePolls = 0;
        while (System.currentTimeMillis() < deadline) {
            if (new java.io.File(System.getProperty("tower.stop")).exists()) break; // run.py asks to stop: the agent waits forever
            Agent a = Agent.getAgent("main");
            if (a != null && !a.hasActiveIntentions() && !a.hasEvents()) {
                idlePolls++;
                if (idlePolls >= 6) { // ~1.5s idle after triggering
                    printFinalState();
                    System.exit(1);
                }
            } else {
                idlePolls = 0;
            }
            Thread.sleep(250);
        }

        System.err.println("[TowerHarness] Timed out waiting for Towerworld agent to finish.");
        printFinalState();
        System.exit(3);
    }
}
