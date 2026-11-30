import java.io.IOException;
import java.net.ConnectException;
import java.net.InetAddress;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.net.UnknownHostException;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;

/** Checks public HTTPS reachability from Android without logging response bodies or addresses. */
public final class RuntimeNetworkProbe {
    public static void main(String[] args) throws Exception {
        check("android_connectivity", "https://connectivitycheck.gstatic.com/generate_204");
        check("douyin_web", "https://www.douyin.com/");
        check("douyin_api_host", "https://api.amemv.com/");
    }

    private static void check(String endpoint, String address) throws Exception {
        URI target = URI.create(address);
        HttpsURLConnection connection = null;
        String outcome;
        try {
            InetAddress.getAllByName(target.getHost());
            connection = (HttpsURLConnection) target.toURL().openConnection();
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(4000);
            connection.setInstanceFollowRedirects(false);
            outcome = "http_" + connection.getResponseCode();
        } catch (UnknownHostException error) {
            outcome = "dns_failed";
        } catch (SSLException error) {
            outcome = "tls_failed";
        } catch (ConnectException error) {
            outcome = "connect_failed";
        } catch (SocketTimeoutException error) {
            outcome = "timeout";
        } catch (IOException error) {
            outcome = "io_failed";
        } finally {
            if (connection != null) {
                connection.disconnect();
            }
        }
        System.out.println(endpoint + "=" + outcome);
    }
}
