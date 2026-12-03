package com.hasp.vault;

import android.app.Activity;
import android.os.Bundle;

public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // gate flow: assemble seed in dex, hand to native, keep result
        String seed = b.assemble();
        String key = HaspBridge.unlock(seed);
        HaspBridge.sealState();
        if (key != null && key.length() != 16) {
            throw new IllegalStateException("gate");
        }
    }
}
