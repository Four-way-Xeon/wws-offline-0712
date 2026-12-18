//! Local BaseApp session transport. No Account or scene is created by this layer.
use std::collections::HashMap;
use std::io;
use std::net::{IpAddr, SocketAddr};
use std::sync::Arc;
use std::time::{Duration, Instant};

use blowfish::Blowfish;
use rand::RngCore;
use wgtk::app::base;
#[cfg(test)]
use wgtk::script::Script;
use crate::account_bootstrap::{self, Account, InitialAccount};

struct PendingSession {
    peer_ip: IpAddr,
    expires: Instant,
    cipher: Arc<Blowfish>,
}

pub struct BaseTransport {
    app: base::App,
    pending: HashMap<u32, PendingSession>,
    initial_account: Option<InitialAccount>,
}

impl BaseTransport {
    #[cfg(test)]
    pub fn bind(address: SocketAddr) -> io::Result<Self> {
        if !address.ip().is_loopback() {
            return Err(io::Error::new(io::ErrorKind::PermissionDenied, "BaseApp must bind to loopback"));
        }
        Ok(Self { app: base::App::new(address, Script::default())?, pending: HashMap::new(), initial_account: None })
    }

    pub fn bind_wows(address: SocketAddr, schema: &serde_json::Value) -> io::Result<Self> {
        if !address.ip().is_loopback() {
            return Err(io::Error::new(io::ErrorKind::PermissionDenied, "BaseApp must bind to loopback"));
        }
        let mut app = base::App::new(address, account_bootstrap::creation_script(schema)?)?;
        app.register::<Account>().map_err(|error| io::Error::new(io::ErrorKind::InvalidData, error.to_string()))?;
        Ok(Self { app, pending: HashMap::new(), initial_account: None })
    }

    // Not activated in the production login path until native method dispatch and
    // the full port synchronization sequence have been implemented and verified.
    #[allow(dead_code)]
    pub fn set_initial_account(&mut self, account: InitialAccount) {
        self.initial_account = Some(account);
    }

    pub fn address(&self) -> io::Result<SocketAddr> { self.app.addr() }

    // The LoginApp will call this only once its Account initialization is ready.
    // Until then production logins still return NoBaseApp.
    #[allow(dead_code)]
    pub fn stage_session(&mut self, peer_ip: IpAddr, cipher: Arc<Blowfish>) -> io::Result<u32> {
        if !peer_ip.is_loopback() {
            return Err(io::Error::new(io::ErrorKind::PermissionDenied, "Local sessions only"));
        }
        self.pending.retain(|_, session| session.expires > Instant::now());
        if self.pending.len() >= 32 {
            return Err(io::Error::new(io::ErrorKind::WouldBlock, "Pending session limit"));
        }
        let key = loop {
            let value = rand::rngs::OsRng.next_u32();
            if value != 0 && !self.pending.contains_key(&value) { break value; }
        };
        self.pending.insert(key, PendingSession { peer_ip, cipher, expires: Instant::now() + Duration::from_secs(30) });
        Ok(key)
    }

    fn take_session(&mut self, key: u32, peer: SocketAddr) -> Option<Arc<Blowfish>> {
        let session = self.pending.get(&key)?;
        if session.expires <= Instant::now() {
            self.pending.remove(&key);
            return None;
        }
        if session.peer_ip != peer.ip() { return None; }
        Some(self.pending.remove(&key)?.cipher)
    }

    /// Poll for at most the supplied interval. Events contain no keys or credentials.
    pub fn poll(&mut self, interval: Duration) -> io::Result<Option<&'static str>> {
        match self.app.poll_until(Instant::now() + interval) {
            base::Event::Timeout => Ok(None),
            base::Event::Login(login) => {
                let Some(cipher) = self.take_session(login.login_key, login.addr) else {
                    return Ok(Some("base-session-rejected"));
                };
                if self.app.answer_login_success(login.addr, cipher).is_some() {
                    Ok(Some("base-session-established"))
                } else {
                    Err(io::Error::new(io::ErrorKind::InvalidData, "BaseApp lost pending request"))
                }
            }
            base::Event::EnableEntities(event) => {
                if let Some(account) = self.initial_account.as_ref() {
                    self.app.create_base_player::<Account>(event.client, account.clone())?;
                    return Ok(Some("base-account-entity-created-port-sync-pending"));
                }
                // No false success: Account creation and WoWS-specific schema dispatch
                // must exist before keeping a native client connected here.
                self.app.disconnect(event.client)?;
                Ok(Some("base-account-not-ready"))
            }
            base::Event::Disconnected(_) => Ok(Some("base-session-closed")),
            base::Event::IoError(error) => Err(error.error),
            _ => Ok(Some("base-unhandled-event")),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use blowfish::cipher::KeyInit;
    use std::thread;
    use wgtk::app::base::element::{LoginKey, SessionKey};
    use wgtk::net::bundle::{Bundle, NextElementReader};
    use wgtk::net::proto::Protocol;
    use wgtk::net::socket::PacketSocket;

    fn cipher() -> Arc<Blowfish> { Arc::new(Blowfish::new_from_slice(b"local-test-session-only").unwrap()) }

    #[test]
    fn tickets_are_peer_bound_single_use_and_expire() {
        let mut base = BaseTransport::bind("127.0.0.1:0".parse().unwrap()).unwrap();
        let key = base.stage_session("127.0.0.1".parse().unwrap(), cipher()).unwrap();
        assert!(base.take_session(key, "127.0.0.2:1234".parse().unwrap()).is_none());
        assert!(base.take_session(key, "127.0.0.1:1234".parse().unwrap()).is_some());
        assert!(base.take_session(key, "127.0.0.1:1234".parse().unwrap()).is_none());
        let key = base.stage_session("127.0.0.1".parse().unwrap(), cipher()).unwrap();
        base.pending.get_mut(&key).unwrap().expires = Instant::now() - Duration::from_secs(1);
        assert!(base.take_session(key, "127.0.0.1:1234".parse().unwrap()).is_none());
        assert!(BaseTransport::bind("0.0.0.0:0".parse().unwrap()).is_err());
    }

    #[test]
    fn baseapp_login_replies_with_encrypted_session_over_udp() {
        let mut base = BaseTransport::bind("127.0.0.1:0".parse().unwrap()).unwrap();
        let address = base.address().unwrap();
        let cipher = cipher();
        let ticket = base.stage_session("127.0.0.1".parse().unwrap(), Arc::clone(&cipher)).unwrap();
        let worker = thread::spawn(move || {
            assert_eq!(base.poll(Duration::from_secs(3)).unwrap(), Some("base-session-established"));
        });
        let mut socket = PacketSocket::bind("127.0.0.1:0".parse().unwrap()).unwrap();
        socket.set_recv_timeout(Some(Duration::from_secs(3))).unwrap();
        socket.set_encryption(address, cipher);
        let mut protocol = Protocol::new();
        let mut request = Bundle::new();
        request.element_writer().write_simple_request(LoginKey { login_key: ticket, attempt_num: 0, unk: 0 }, 37).unwrap();
        protocol.off_channel(address).prepare(&mut request, false);
        socket.send_bundle_without_encryption(&request, address).unwrap();
        let (packet, peer) = socket.recv().unwrap(); // Decryption checks the Mercury encryption trailer.
        let mut channel = protocol.accept(packet, peer).unwrap();
        let bundle = channel.next_bundle().unwrap();
        match bundle.element_reader().next().unwrap() {
            NextElementReader::Reply(reply) => {
                assert_eq!(reply.request_id(), 37);
                let _session = reply.read_simple::<SessionKey>().unwrap();
            }
            _ => panic!("Expected encrypted BaseApp login reply"),
        }
        worker.join().unwrap();
    }

    #[test]
    fn enable_entities_sends_wows_account_creation_over_encrypted_udp() {
        use wgtk::app::base::element::EnableEntities;
        use wgtk::app::client::element::{CreateBasePlayer, id};
        use wgtk::app::dispatch::ScriptDispatch;
        use wgtk::script::{StringValue, Value};

        let schema: serde_json::Value = account_bootstrap::test_schema();
        let dispatch = ScriptDispatch::new(account_bootstrap::creation_script(&schema).unwrap());
        let mut base = BaseTransport::bind_wows("127.0.0.1:0".parse().unwrap(), &schema).unwrap();
        base.set_initial_account(InitialAccount::local("OfflinePlayer".to_string()).unwrap());
        let address = base.address().unwrap();
        let cipher = cipher();
        let ticket = base.stage_session("127.0.0.1".parse().unwrap(), Arc::clone(&cipher)).unwrap();
        let worker = thread::spawn(move || {
            assert_eq!(base.poll(Duration::from_secs(3)).unwrap(), Some("base-session-established"));
            assert_eq!(base.poll(Duration::from_secs(3)).unwrap(), Some("base-account-entity-created-port-sync-pending"));
            // The app flushes its outbox at the next poll.
            assert_eq!(base.poll(Duration::from_millis(100)).unwrap(), None);
        });
        let mut socket = PacketSocket::bind("127.0.0.1:0".parse().unwrap()).unwrap();
        socket.set_recv_timeout(Some(Duration::from_secs(3))).unwrap();
        socket.set_encryption(address, cipher);
        let mut protocol = Protocol::new();
        let mut request = Bundle::new();
        request.element_writer().write_simple_request(LoginKey { login_key: ticket, attempt_num: 0, unk: 0 }, 51).unwrap();
        protocol.off_channel(address).prepare(&mut request, false);
        socket.send_bundle_without_encryption(&request, address).unwrap();
        let (packet, peer) = socket.recv().unwrap();
        let mut channel = protocol.accept(packet, peer).unwrap();
        let reply = channel.next_bundle().unwrap();
        let session = match reply.element_reader().next().unwrap() {
            NextElementReader::Reply(reply) => reply.read_simple::<SessionKey>().unwrap(),
            _ => panic!("Expected BaseApp session reply"),
        };
        let mut enable = Bundle::new();
        enable.element_writer().write_simple(session).unwrap();
        enable.element_writer().write_simple(EnableEntities {}).unwrap();
        protocol.off_channel(address).prepare(&mut enable, false);
        socket.send_bundle(&enable, address).unwrap();
        let (packet, peer) = socket.recv().unwrap();
        let mut channel = protocol.accept(packet, peer).unwrap();
        let created = channel.next_bundle().unwrap();
        match created.element_reader().next().unwrap() {
            NextElementReader::Element(element) => {
                assert_eq!(element.id(), id::CREATE_BASE_PLAYER);
                let account = element.read::<CreateBasePlayer, _>(&dispatch).unwrap().element;
                assert_eq!(account.entity_type_id, 3);
                assert_eq!(account.entity_components_count, 0);
                let Value::Dict(data) = account.entity_data.as_ref() else { panic!("Expected account fields") };
                assert_eq!(data.get("name"), Some(&Value::String(StringValue::String("OfflinePlayer".to_string()))));
                assert_eq!(data.get("spaID"), Some(&Value::Int64(1)));
            }
            _ => panic!("Expected Account creation element"),
        }
        worker.join().unwrap();
    }
}

