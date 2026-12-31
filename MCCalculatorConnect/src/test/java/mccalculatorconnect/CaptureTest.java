package mccalculatorconnect;

import java.util.*;
import mccalculatorconnect.RemoteMenu.*;

public class CaptureTest {
    private static Group input(Object id, Object tag) {
        return new Group("INPUT", List.of(new Part(id, tag, "Test", null, 1, "")), 0, 1);
    }

    public static void main(String[] args) {
        List<Group> rows = new ArrayList<>();
        Object item = new Object();
        for (int i = 0; i < 169; i++) RemoteJei.merge(rows, input(item, null));
        if (rows.size() != 1 || rows.get(0).amount() != 169) throw new AssertionError();
        RemoteJei.merge(rows, input(item, "variant"));
        RemoteJei.merge(rows, new Group("OUTPUT", rows.get(0).choices(), 0, 1));
        RemoteJei.merge(rows, new Group("CATALYST", rows.get(0).choices(), 0, 1));
        if (rows.size() != 4) throw new AssertionError();
        rows.clear();
        for (int i = 0; i < 169; i++) RemoteJei.merge(rows, input(new Object(), null));
        if (rows.size() != 169) throw new AssertionError();
        Entry catalyst = new Entry(new Group("CATALYST", rows.get(0).choices(), 0, 1));
        if (!catalyst.kept) throw new AssertionError();
        Entry output = new Entry(new Group("OUTPUT", List.of(
            new Part(item, null, "A", null, 2, ""), new Part(item, null, "B", null, 4, "")), 0, 3));
        output.cycle(1);
        if (!output.quantity.equals("12")) throw new AssertionError();
        output.quantity = "17";
        output.chance = "2.62";
        output.cycle(-1);
        Entry saved = new Entry(output);
        if (!output.quantity.equals("17") || !output.problem().isEmpty()) throw new AssertionError();
        for (String bad : List.of("0", "101", "NaN", "-2", "")) {
            output.chance = bad;
            if (output.problem().isEmpty()) throw new AssertionError(bad);
        }
        output.chance = "100";
        for (String bad : List.of("0", "1.5", "-1", "")) {
            output.quantity = bad;
            if (output.problem().isEmpty()) throw new AssertionError(bad);
        }
        if (!saved.quantity.equals("17") || !saved.chance.equals("2.62")) throw new AssertionError();
    }
}
