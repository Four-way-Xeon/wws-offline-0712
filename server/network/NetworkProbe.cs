using System;
using System.Net;
using System.Net.Sockets;

internal static class NetworkProbe {
    private static int Connect(string address, int port) {
        using (var socket = new Socket(IPAddress.Parse(address).AddressFamily, SocketType.Stream, ProtocolType.Tcp)) {
            try {
                IAsyncResult pending = socket.BeginConnect(IPAddress.Parse(address), port, null, null);
                if (!pending.AsyncWaitHandle.WaitOne(5000)) return 10060;
                socket.EndConnect(pending);
                return 0;
            } catch (SocketException error) { return error.ErrorCode; }
        }
    }
    public static int Main(string[] args) {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        int local;
        listener.Start();
        try { local = Connect("127.0.0.1", ((IPEndPoint)listener.LocalEndpoint).Port); }
        finally { listener.Stop(); }
        int remote = Connect("1.1.1.1", 443);
        Console.WriteLine("{\"loopbackCode\":" + local + ",\"externalIPv4Code\":" + remote + "}");
        bool expectBlock = args.Length == 1 && args[0] == "--expect-block";
        return local == 0 && (expectBlock ? remote == 10013 : remote == 0) ? 0 : 1;
    }
}
