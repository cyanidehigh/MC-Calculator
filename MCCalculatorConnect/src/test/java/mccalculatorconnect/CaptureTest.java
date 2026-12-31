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
    }
}
