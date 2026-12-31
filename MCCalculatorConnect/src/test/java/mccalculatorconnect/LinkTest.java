package mccalculatorconnect;

import com.google.gson.JsonParser;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;

// Run against a temporary desktop profile only.
public class LinkTest {
    public static void main(String[] args) throws Exception {
        LiveLink.start(Path.of(args[0]));
        for (int i = 0; i < 60 && LiveLink.live() == null; i++) Thread.sleep(100);
        var session = LiveLink.live();
        if (session == null || !session.profile().equals("Link test")) throw new AssertionError();
        var recipe = JsonParser.parseString("""
            {"output":{"item":"Test gear","amount":4,"unit":"item"},"machine":"Test press",
             "inputs":[{"item":"Mould","amount":1,"unit":"item","consumed":false},
                       {"item":"Water","amount":250,"unit":"mB","consumed":true}],
             "chance":25,"preferred":true,"base":true}
            """).getAsJsonObject();
        for (String expected : new String[]{"Saved", "Recipe already exists"}) {
            var reply = LiveLink.save(session, recipe).get(10, TimeUnit.SECONDS);
            if (!expected.equals(reply)) throw new AssertionError(reply);
            System.out.println(reply);
        }
    }
}
