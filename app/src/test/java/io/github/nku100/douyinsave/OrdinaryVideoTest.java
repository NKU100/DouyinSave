package io.github.nku100.douyinsave;

import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;

public class OrdinaryVideoTest {
    public static class Post {
        public boolean isAd;
        int type;
        Boolean paid = false;
        Boolean limited = false;
        String id = "12345";
        Object video = new Object();

        public int getAwemeType() { return type; }
        public Object getVideo() { return video; }
        public String getAid() { return id; }
        public Boolean isPaidSeries() { return paid; }
        public Boolean isLimitedFreeSeries() { return limited; }
    }

    @Test
    public void readsTheOriginalVideoAndId() throws ReflectiveOperationException {
        var post = new Post();
        var item = new OrdinaryVideo(Post.class).read(post);
        assertEquals("12345", item.id());
        assertSame(post.video, item.video());
    }

    @Test
    public void excludesAdsAndBothKindsOfSeries() throws ReflectiveOperationException {
        var reader = new OrdinaryVideo(Post.class);
        var post = new Post();
        post.isAd = true;
        assertNull(reader.read(post));
        post.isAd = false;
        post.paid = true;
        assertNull(reader.read(post));
        post.paid = false;
        post.limited = true;
        assertNull(reader.read(post));
        post.limited = null;
        assertNull(reader.read(post));
    }

    @Test
    public void excludesNonVideosAndMissingContent() throws ReflectiveOperationException {
        var reader = new OrdinaryVideo(Post.class);
        assertNull(reader.read(null));
        var post = new Post();
        post.type = 1;
        assertNull(reader.read(post));
        post.type = 0;
        post.video = null;
        assertNull(reader.read(post));
    }

    @Test
    public void excludesInvalidFileIdentifiers() throws ReflectiveOperationException {
        var reader = new OrdinaryVideo(Post.class);
        var post = new Post();
        for (String id : new String[]{null, "", "12/3", "1234567890123456789012345"}) {
            post.id = id;
            assertNull(reader.read(post));
        }
    }
}
