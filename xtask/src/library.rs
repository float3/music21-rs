//! What music21j-rs has of music21, read from its TypeScript source: music21j's,
//! with the modules in `typescript/src` in place of its own, the members in
//! `typescript/src/members` added to its classes and the functions in
//! `typescript/src/functions` added to its modules.
//!
//! Its modules, classes and members are named as music21's are, so each is
//! looked for as written: `chord.Chord.commonName`, in `chord.ts`.

use std::collections::{BTreeMap, BTreeSet};
use std::error::Error;
use std::fs;
use std::path::Path;

use crate::node::LIBRARY;

/// music21j's source, from the workspace root.
const MUSIC21J: &str = "music21j/src";

/// How the source indents a class's members, and their bodies further.
const INDENT: &str = "    ";

/// What may stand before a public member's name.
const MODIFIERS: [&str; 7] = [
    "override ",
    "static ",
    "readonly ",
    "async ",
    "get ",
    "set ",
    "* ",
];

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
    /// Reads both folders. Finding nothing means that the submodule is missing
    /// or that music21j is formatted in a way this does not read.
    pub fn read(workspace_root: &Path) -> Result<Self, Box<dyn Error>> {
        let own = workspace_root.join(LIBRARY).join("src");
        let mut modules = read_modules(&workspace_root.join(MUSIC21J))?;
        let members = read_modules(&own.join("members"))?;
        let functions = read_modules(&own.join("functions"))?;
        modules.extend(read_modules(&own)?);

        let mut library = Self { modules };
        library.add_members(members);
        library.add_functions(functions);
        if !library.has_member("chord", "Chord", "commonName") {
            return Err(format!("no Chord.commonName was read from {MUSIC21J}").into());
        }
        Ok(library)
    }

    /// Adds what the classes of `members/chord.ts` declare to `chord.ts`'s.
    fn add_members(&mut self, members: BTreeMap<String, Module>) {
        for (name, module) in members {
            let Some(original) = self.modules.get_mut(&name) else {
                continue;
            };
            for (class, added) in module.classes {
                if let Some(class) = original.classes.get_mut(&class) {
                    class.members.extend(added.members);
                }
            }
        }
    }

    /// Adds the functions of `functions/roman.ts` to `roman.ts`'s.
    fn add_functions(&mut self, functions: BTreeMap<String, Module>) {
        for (name, module) in functions {
            self.modules
                .entry(name)
                .or_default()
                .functions
                .extend(module.functions);
        }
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

/// Every TypeScript module in a folder, by name.
fn read_modules(folder: &Path) -> Result<BTreeMap<String, Module>, Box<dyn Error>> {
    let mut modules = BTreeMap::new();
    let entries =
        fs::read_dir(folder).map_err(|err| format!("{} is unreadable: {err}", folder.display()))?;
    for entry in entries {
        let path = entry?.path();
        if path.extension().is_some_and(|extension| extension == "ts")
            && let Some(name) = path.file_stem().and_then(|stem| stem.to_str())
        {
            modules.insert(name.to_string(), Module::read(&fs::read_to_string(&path)?));
        }
    }
    Ok(modules)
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
    fn added_members_join_the_class_they_are_for() {
        const MEMBERS: &str = "\
export class Note extends note.Note {
    override get fullName(): string {
        return '';
    }
}
";
        let mut library = library();
        library.add_members(BTreeMap::from([(
            "note".to_string(),
            Module::read(MEMBERS),
        )]));
        assert!(library.has_member("note", "Note", "fullName"));
        assert!(library.has_member("note", "Note", "volume"));
        assert!(!library.has_member("note", "NotRest", "fullName"));
    }

    #[test]
    fn added_functions_join_the_module_they_are_for() {
        const FUNCTIONS: &str = "\
export function noteFromName(name: string): Note {
    return new Note(name);
}
";
        let mut library = library();
        library.add_functions(BTreeMap::from([(
            "note".to_string(),
            Module::read(FUNCTIONS),
        )]));
        assert!(library.has_function("note", "noteFromName"));
        assert!(library.has_class("note", "Note"));
    }

    #[test]
    fn a_class_has_what_it_inherits() {
        let library = library();
        assert!(library.has_member("note", "Note", "volume"));
        assert!(library.has_member("note", "Note", "stemDirection"));
        assert!(library.has_member("note", "Note", "id"));
        assert!(!library.has_member("note", "NotRest", "isNote"));
    }
}
