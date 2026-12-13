//! What Music21TS has of music21, read from its TypeScript source.
//!
//! Its classes name their members as music21 does, so a member is looked for
//! as written: `commonName`, not `common_name`.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use crate::node::LIBRARY;

/// The public members of every class the library exports.
pub struct Library {
    classes: BTreeMap<String, BTreeSet<String>>,
}

impl Library {
    /// Reads `typescript/src`. A checkout without it has no classes.
    pub fn read(workspace_root: &Path) -> Self {
        let mut classes = BTreeMap::new();
        let entries = fs::read_dir(workspace_root.join(LIBRARY).join("src"));
        for entry in entries.into_iter().flatten().flatten() {
            let path = entry.path();
            if path.extension().is_some_and(|extension| extension == "ts")
                && let Ok(text) = fs::read_to_string(&path)
            {
                classes.extend(exported_classes(&text));
            }
        }
        Self { classes }
    }

    pub fn has_class(&self, class: &str) -> bool {
        self.classes.contains_key(class)
    }

    pub fn has_member(&self, class: &str, member: &str) -> bool {
        self.classes
            .get(class)
            .is_some_and(|members| members.contains(member))
    }
}

/// Each `export class` of a file with its public methods and getters.
fn exported_classes(text: &str) -> BTreeMap<String, BTreeSet<String>> {
    let mut classes = BTreeMap::new();
    let mut lines = text.lines();
    while let Some(line) = lines.next() {
        let Some(rest) = line.strip_prefix("export class ") else {
            continue;
        };
        // The class ends at the first brace in the first column.
        let members = lines
            .by_ref()
            .take_while(|line| !line.starts_with('}'))
            .filter_map(public_member)
            .collect();
        classes.insert(identifier(rest), members);
    }
    classes
}

/// The name a line of a class body declares, if it opens a public method or
/// getter. Members are indented two spaces, and their bodies further.
fn public_member(line: &str) -> Option<String> {
    let mut rest = line.strip_prefix("  ")?;
    if rest.starts_with(' ') {
        return None;
    }
    for modifier in ["static ", "async ", "get "] {
        rest = rest.strip_prefix(modifier).unwrap_or(rest);
    }
    let name = identifier(rest);
    let is_method = rest[name.len()..].starts_with(['(', '<']);
    (is_method && !name.is_empty() && name != "constructor").then_some(name)
}

/// The identifier a text starts with.
fn identifier(text: &str) -> String {
    text.chars()
        .take_while(|c| c.is_alphanumeric() || matches!(c, '_' | '$'))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    const SOURCE: &str = "\
class Hidden {
  shout(): void {}
}

export class Pitch {
  private readonly info: PitchInfo;

  private constructor(info: PitchInfo) {
    this.info = info;
  }

  static fromName(name: string): Pitch {
    return new Pitch(pitchFromName(name));
  }

  get midi(): number {
    return this.info.midi;
  }

  private secret(): void {}

  transpose(
    intervalName: string,
  ): Pitch {
    return transposed(this, intervalName);
  }
}

export function loose(): void {}
";

    #[test]
    fn only_public_members_of_exported_classes_count() {
        let classes = exported_classes(SOURCE);
        assert_eq!(classes.len(), 1);
        let members: Vec<&str> = classes["Pitch"].iter().map(String::as_str).collect();
        assert_eq!(members, ["fromName", "midi", "transpose"]);
    }

    /// The scan reads the library as it is formatted today; a reformat that
    /// hides every member from it fails here.
    #[test]
    fn the_library_s_own_classes_are_read() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let library = Library::read(&root);
        assert!(library.has_class("Chord"));
        assert!(library.has_member("Chord", "commonName"));
        assert!(library.has_member("Pitch", "transpose"));
        assert!(!library.has_member("Pitch", "commonName"));
    }
}
