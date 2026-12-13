//! What music21ts has of music21, read from its TypeScript source.
//!
//! Its modules, classes and members are named as music21's are, so each is
//! looked for as written: `chord.Chord.commonName`, in `chord.ts`.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use crate::node::LIBRARY;

/// How the source indents a class's members, and their bodies further.
const INDENT: &str = "    ";

/// What may stand before a public member's name.
const MODIFIERS: [&str; 6] = ["static ", "readonly ", "async ", "get ", "set ", "* "];

/// What the library exports, by module: `chord` for `chord.ts`.
pub struct Library {
    modules: BTreeMap<String, Module>,
}

#[derive(Default)]
struct Module {
    classes: BTreeMap<String, Class>,
    functions: BTreeSet<String>,
}

#[derive(Default)]
struct Class {
    /// What it extends, as written: `NotRest`, `base.Music21Object`.
    parent: Option<String>,
    /// Its own public fields, accessors and methods.
    members: BTreeSet<String>,
}

impl Library {
    /// Reads `typescript/src`. A checkout without it has no modules.
    pub fn read(workspace_root: &Path) -> Self {
        let mut modules = BTreeMap::new();
        let entries = fs::read_dir(workspace_root.join(LIBRARY).join("src"));
        for entry in entries.into_iter().flatten().flatten() {
            let path = entry.path();
            if path.extension().is_some_and(|extension| extension == "ts")
                && let Some(name) = path.file_stem().and_then(|stem| stem.to_str())
                && let Ok(text) = fs::read_to_string(&path)
            {
                modules.insert(name.to_string(), Module::read(&text));
            }
        }
        Self { modules }
    }

    pub fn has_class(&self, module: &str, class: &str) -> bool {
        self.class(module, class).is_some()
    }

    pub fn has_function(&self, module: &str, function: &str) -> bool {
        self.modules
            .get(module)
            .is_some_and(|module| module.functions.contains(function))
    }

    /// Whether a class has a member, its own or inherited.
    pub fn has_member(&self, module: &str, class: &str, member: &str) -> bool {
        let Some(found) = self.class(module, class) else {
            return false;
        };
        if found.members.contains(member) {
            return true;
        }
        let Some(parent) = &found.parent else {
            return false;
        };
        let (module, class) = parent.split_once('.').unwrap_or((module, parent));
        self.has_member(module, class, member)
    }

    fn class(&self, module: &str, class: &str) -> Option<&Class> {
        self.modules.get(module)?.classes.get(class)
    }
}

impl Module {
    fn read(text: &str) -> Self {
        let mut module = Self::default();
        let mut lines = text.lines();
        while let Some(line) = lines.next() {
            let line = line.strip_prefix("export ").unwrap_or_default();
            let line = line.strip_prefix("abstract ").unwrap_or(line);
            if let Some(rest) = line.strip_prefix("function ") {
                module.functions.insert(identifier(rest));
            }
            let Some(rest) = line.strip_prefix("class ") else {
                continue;
            };
            // The class ends at the first brace in the first column.
            let members = lines
                .by_ref()
                .take_while(|line| !line.starts_with('}'))
                .filter_map(public_member)
                .collect();
            let parent = rest
                .split_once(" extends ")
                .map(|(_, parent)| parent.trim_end_matches(['{', ' ']).to_string());
            module
                .classes
                .insert(identifier(rest), Class { parent, members });
        }
        module
    }
}

/// The public member a line of a class body declares, if it declares one.
fn public_member(line: &str) -> Option<String> {
    let mut rest = line.strip_prefix(INDENT)?;
    for modifier in MODIFIERS {
        rest = rest.strip_prefix(modifier).unwrap_or(rest);
    }
    let name = identifier(rest);
    let is_member = rest[name.len()..]
        .trim_start_matches(['?', '!', ' '])
        .starts_with(['(', '<', ':', '=', ';']);
    let is_public = !name.starts_with('_') && name != "constructor";
    (is_member && is_public && !name.is_empty()).then_some(name)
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

    const NOTE: &str = "\
import * as base from './base.js';

class Hidden {
    shout(): void {}
}

export class NotRest extends base.Music21Object {
    stemDirection: string = undefined;
    protected _noteheadFill;
    private secret(): void {}

    constructor(ql: number = 1.0) {
        super(ql);
    }

    get volume(): number {
        return this.level;
    }
}

export class Note extends NotRest {
    isNote: boolean = true;

    static fromPitch<T>(p: T): Note {
        return new Note(p);
    }

    transpose(
        interval: string,
    ): Note {
        return this;
    }
}

export function noteheads(): void {}
function loose(): void {}
";

    const BASE: &str = "\
export abstract class Music21Object {
    id?: string;
}
";

    fn library() -> Library {
        let modules = [("note", NOTE), ("base", BASE)]
            .map(|(name, text)| (name.to_string(), Module::read(text)));
        Library {
            modules: modules.into(),
        }
    }

    #[test]
    fn only_what_is_exported_and_public_counts() {
        let library = library();
        let members: Vec<&str> = library.modules["note"].classes["Note"]
            .members
            .iter()
            .map(String::as_str)
            .collect();
        assert_eq!(members, ["fromPitch", "isNote", "transpose"]);
        assert!(!library.has_class("note", "Hidden"));
        assert!(library.has_function("note", "noteheads"));
        assert!(!library.has_function("note", "loose"));
        assert!(!library.has_member("note", "NotRest", "secret"));
        assert!(!library.has_member("note", "NotRest", "constructor"));
    }

    #[test]
    fn a_class_has_what_it_inherits() {
        let library = library();
        assert!(library.has_member("note", "Note", "volume"));
        assert!(library.has_member("note", "Note", "stemDirection"));
        assert!(library.has_member("note", "Note", "id"));
        assert!(!library.has_member("note", "NotRest", "isNote"));
    }

    /// The scan reads the library as it is formatted today; a reformat that
    /// hides every member from it fails here.
    #[test]
    fn the_library_s_own_classes_are_read() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let library = Library::read(&root);
        assert!(library.has_member("chord", "Chord", "commonName"));
        assert!(library.has_member("chord", "Chord", "duration"));
        assert!(library.has_member("pitch", "Pitch", "transpose"));
        assert!(library.has_member("key", "Key", "sharps"));
        assert!(!library.has_member("pitch", "Pitch", "commonName"));
        assert!(library.has_function("interval", "notesToGeneric"));
    }
}
