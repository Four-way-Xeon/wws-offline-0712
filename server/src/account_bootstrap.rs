//! Account creation payload, derived from this installed client's entity contracts.
//! This is only the initial entity. Port catalogue, inventory/datahub and method
//! dispatch are deliberately NOT implied by successfully encoding this payload.
use std::io;
use std::sync::Arc;

use serde_json::Value as Json;
use wgtk::script::{Component, Entity, Interface, Property, PropertyFlags, Script, Ty};
#[cfg(test)]
use wgtk::script::{StringValue, Value};

wgtk::entity_schema! { pub Account {} }
wgtk::script_dict! {
    #[derive(Debug, Clone)]
    pub struct InitialAccount {
        pub name: String,
        pub spaID: i64,
        pub attrs: u64,

    }
}

fn invalid(message: &str) -> io::Error { io::Error::new(io::ErrorKind::InvalidData, message) }

fn interface(name: &str) -> Interface {
    Interface { name: name.into(), implements: Vec::new(), properties: Vec::new(),
        temp_properties: Vec::new(), client_methods: Vec::new(), base_methods: Vec::new(), cell_methods: Vec::new() }
}

fn initial_type(script: &mut Script, schema: &Json, spec: &Json, depth: usize) -> io::Result<Ty> {
    if depth > 32 { return Err(invalid("Type alias nesting limit")); }
    let kind = spec["kind"].as_str().ok_or_else(|| invalid("Missing property type"))?;
    if let Some(alias) = schema["aliases"].get(kind) {
        return initial_type(script, schema, alias, depth + 1);
    }
    script.tys.find(kind).ok_or_else(|| invalid("Unsupported initial Account property type"))
}

/// Compile only Account's initial base-player layout, retaining every entity id and
/// component count. This is not a complete WoWS method table. It must not be used to
/// dispatch arbitrary entity methods until their actual wire ids are established.
pub fn creation_script(schema: &Json) -> io::Result<Script> {
    if schema["build"].as_str() != Some("0.7.12.1219756") {
        return Err(invalid("Unsupported native contract build"));
    }
    let mut script = Script::default();
    let entities = schema["entities"].as_object().ok_or_else(|| invalid("Missing entities"))?;
    let mut ordered = entities.iter().collect::<Vec<_>>();
    ordered.sort_by_key(|(_, contract)| contract["entity_id"].as_u64().unwrap_or(0));
    for (index, (name, contract)) in ordered.into_iter().enumerate() {
        if contract["entity_id"].as_u64() != Some(index as u64 + 1) {
            return Err(invalid("Noncontiguous entity ids"));
        }
        let mut own = interface(name);
        if name == "Account" {
            if index + 1 != 3 { return Err(invalid("Unexpected Account entity id")); }
            for prop in contract["properties"].as_array().ok_or_else(|| invalid("Missing properties"))? {
                if prop["flags"].as_str() != Some("BASE_AND_CLIENT") { continue; }
                own.properties.push(Property {
                    name: Arc::from(prop["name"].as_str().ok_or_else(|| invalid("Missing property name"))?),
                    ty: initial_type(&mut script, schema, &prop["type"], 0)?,
                    flags: PropertyFlags::BaseAndClient, persistent: false, identifier: false,
                    indexed: false, database_len: None, default: None, volatile: false, detail_level: None,
                });
            }
            let fields = own.properties.iter().map(|prop| prop.name.as_ref()).collect::<Vec<_>>();
            if fields != ["name", "spaID", "attrs"] {
                return Err(invalid("Unexpected Account creation fields/order"));
            }
        }
        script.entities.push(Entity { interface: own, parent: None, id: index + 1, from_extension: None });
    }
    if script.entities.get(2).map(|e| e.interface.name.as_ref()) != Some("Account") {
        return Err(invalid("Missing Account declaration"));
    }
    let components = schema["components"].as_object().ok_or_else(|| invalid("Missing component contracts"))?;
    let mut ordered = components.iter().collect::<Vec<_>>();
    ordered.sort_by_key(|(_, contract)| contract["declaration_index"].as_u64().unwrap_or(0));
    for (name, contract) in ordered {
        let targets = contract["of_entities"].as_array().ok_or_else(|| invalid("Missing component targets"))?;
        if !targets.iter().any(|entity| entity.as_str() == Some("Account")) { continue; }
        if contract["properties"].as_array().ok_or_else(|| invalid("Missing component properties"))?
            .iter().any(|prop| prop["flags"].as_str() == Some("BASE_AND_CLIENT")) {
            return Err(invalid("Account component initialization requires another codec"));
        }
        script.static_components.push(Component {
            name: name.as_str().into(), of_entities: vec!["Account".into()],
            interface: interface(name), has_client_class: false,
        });
    }
    if script.static_components.len() > u8::MAX as usize { return Err(invalid("Too many Account components")); }
    Ok(script)
}

impl InitialAccount {
    #[allow(dead_code)]
    pub fn local(name: String) -> io::Result<Self> {
        if name.is_empty() || name.chars().count() > 32 { return Err(invalid("Invalid local display name")); }
        Ok(Self { name, spaID: 1, attrs: 0 })
    }

    #[cfg(test)]
    pub fn value(&self) -> Value {
        Value::Dict([
            (Arc::from("name"), Value::String(StringValue::String(self.name.clone()))),
            (Arc::from("spaID"), Value::Int64(self.spaID)),
            (Arc::from("attrs"), Value::UInt64(self.attrs)),

        ].into_iter().collect())
    }
}

// Minimal, synthetic fixture for contributors without a game installation.
#[cfg(test)]
pub(crate) fn test_schema() -> Json {
    #[cfg(feature = "installed-schema")]
    let input = include_str!("../data/native-schema.json");
    #[cfg(not(feature = "installed-schema"))]
    let input = include_str!("../fixtures/account.json");
    serde_json::from_str(input).unwrap()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::borrow::Cow;
    use wgtk::app::client::element::CreateBasePlayer;
    use wgtk::app::dispatch::ScriptDispatch;
    use wgtk::app::entity::ScriptType;
    use wgtk::net::element::Element;

    fn schema() -> Json { test_schema() }

    #[test]
    fn account_creation_matches_contract_bytes() {
        let dispatch = ScriptDispatch::new(creation_script(&schema()).unwrap());
        let account = dispatch.entity_from_id(3).unwrap();
        assert!(InitialAccount::check(&account.data_ty));
        let initial = InitialAccount::local("OfflinePlayer".to_owned()).unwrap();
        let value = initial.value();
        let element = CreateBasePlayer { entity_id: 17, entity_type_id: 3,
            entity_data: Cow::Borrowed(&value), entity_components_count: account.static_components_count };
        let mut bytes = Vec::new();
        element.write(&mut bytes, account).unwrap();
        let mut expected = vec![17, 0, 0, 0, 3, 0, 0, 13];
        expected.extend_from_slice(b"OfflinePlayer");
        expected.extend_from_slice(&1i64.to_le_bytes());
        expected.extend_from_slice(&0u64.to_le_bytes());
        expected.push(0);
        assert_eq!(bytes, expected);
    }

    #[test]
    fn refuses_an_unexpected_client_contract() {
        let mut changed = schema();
        changed["entities"]["Account"]["entity_id"] = 1.into();
        assert!(creation_script(&changed).is_err());
        assert!(InitialAccount::local(String::new()).is_err());
    }
}

