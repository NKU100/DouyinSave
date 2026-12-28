package io.github.nku100.douyinsave;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Names used both by Android reflection and by the host-side DEX checker. */
final class HostBindings {
    static final String PACKAGE = "com.ss.android.ugc.aweme";
    static final String AWEME = PACKAGE + ".feed.model.Aweme";
    static final String VIDEO_URL = PACKAGE + ".feed.model.VideoUrlModel";
    private static final String PANEL = PACKAGE + ".feed.long_press_panel.";
    static final String PANEL_PARAMS = PANEL + "model.LongPressPanelParams";
    static final String SAVE_MODULE = PANEL + "modules.business.homepage.LPPSaveVideoModule";
    static final String TYPE = "getAwemeType";
    static final String ID = "getAid";
    static final String VIDEO = "getVideo";
    static final String AD = "isAd";
    static final String PAID = "isPaidSeries";
    static final String LIMITED = "isLimitedFreeSeries";
    static final String URL_LIST = "getUrlList";
    static final String SERIALIZED = "com.google.gson.annotations.SerializedName";
    static final List<String> PLAY_FIELDS = Collections.unmodifiableList(Arrays.asList(
            "play_addr", "play_addr_h264", "play_addr_bytevc1"));

    private HostBindings() {}
}
