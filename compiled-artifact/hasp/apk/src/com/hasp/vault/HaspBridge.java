package com.hasp.vault;

public class HaspBridge {
    static { System.loadLibrary("hasp"); }
    public static native String unlock(String seed);
    public static native int sealState();
}
