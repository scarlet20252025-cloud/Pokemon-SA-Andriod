package com.saplay.rpgm;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

/**
 * Transparent trampoline that runs one SAF pick and hands the result back to
 * PksaFilePicker, because the stock MainActivity.smali does not override
 * onActivityResult and patching smali for this is fragile.
 */
public class PksaPickerActivity extends Activity {
    public static final String EXTRA_MODE = "mode";   // "import" | "export"
    public static final String EXTRA_TYPE = "mimeType";
    public static final String SOURCE_FILE = "sourceFile";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            Intent intent = getIntent();
            String mode = intent.getStringExtra(EXTRA_MODE);
            Intent saf;
            if ("export".equals(mode)) {
                saf = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                saf.addCategory(Intent.CATEGORY_OPENABLE);
                saf.setType(intent.getStringExtra(EXTRA_TYPE) == null
                        ? "application/octet-stream" : intent.getStringExtra(EXTRA_TYPE));
                String name = intent.getStringExtra(SOURCE_FILE);
                saf.putExtra(Intent.EXTRA_TITLE, name == null ? "save.rxdata" : name);
                if (android.os.Build.VERSION.SDK_INT >= 26) {
                    try {
                        saf.putExtra(android.provider.DocumentsContract.EXTRA_INITIAL_URI,
                                android.net.Uri.parse("content://com.android.externalstorage.documents/"
                                        + "document/primary%3ADownload"));
                    } catch (Throwable ignored) {
                    }
                }
                startActivityForResult(saf, 1);
            } else if ("bg".equals(mode)) {
                saf = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                saf.addCategory(Intent.CATEGORY_OPENABLE);
                saf.setType("image/*");
                if (android.os.Build.VERSION.SDK_INT >= 26) {
                    try {
                        saf.putExtra(android.provider.DocumentsContract.EXTRA_INITIAL_URI,
                                android.net.Uri.parse(
                                        "content://com.android.externalstorage.documents/document/primary%3ADCIM"));
                    } catch (Throwable ignored) {
                    }
                }
                startActivityForResult(saf, 3);
            } else {
                saf = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                saf.addCategory(Intent.CATEGORY_OPENABLE);
                saf.setType("*/*");
                startActivityForResult(saf, 2);
            }
        } catch (Throwable t) {
            finish();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        try {
            PksaFilePicker.onResult(this, getIntent(), requestCode, resultCode, data);
        } catch (Throwable ignored) {
        }
        finish();
    }
}