//! MusicXML, partwise or timewise, plain or compressed (`.mxl`), read by the
//! crate's own reader and turned into what the editor writes ABC from by
//! [`super::stream`]. Timewise is rewritten partwise first, by
//! [`to_partwise`].
//!
//! Three things the editor wants are no part of the score music21 models,
//! and are read off the document beside it: a tablature staff's tuning, a
//! rehearsal mark, and whether a part plays on the drum channel.

use super::{Imported, decode_text, stream::Extras, zip::Archive};
use music21::musicxml::from_musicxml;
use roxmltree::{Document, Node, ParsingOptions};
pub(super) fn read_compressed(archive: &Archive<'_>) -> Result<Imported, String> {
    // The container names the score; failing that, the first XML file in the
    // archive is it.
    let named = match archive.read("META-INF/container.xml")? {
        Some(container) => {
            let text = decode_text(&container);
            let document = parse(&text)?;
            document
                .descendants()
                .find(|node| node.has_tag_name("rootfile"))
                .and_then(|node| node.attribute("full-path"))
                .map(str::to_string)
        }
        None => None,
    };
    let name = named
        .or_else(|| {
            archive
                .names()
                .find(|name| {
                    !name.starts_with("META-INF")
                        && (name.ends_with(".xml") || name.ends_with(".musicxml"))
                })
                .map(str::to_string)
        })
        .ok_or("the archive holds no score")?;
    let score = archive.read(&name)?.ok_or("the archive holds no score")?;
    read(&to_partwise(&decode_text(&score))?)
}

/// A document parsed with DTDs allowed, as the MusicXML of the day has.
fn parse(text: &str) -> Result<Document<'_>, String> {
    let options = ParsingOptions {
        allow_dtd: true,
        ..ParsingOptions::default()
    };
    Document::parse_with_options(text, options).map_err(|err| err.to_string())
}

/// Rewrites timewise MusicXML as the partwise shape the crate reads: each
/// `<measure>` holds one `<part>` per part, and partwise has each `<part>`
/// holding its `<measure>`s. Every header element, each measure's
/// attributes and each part's children stay in order. Any other document
/// is returned unchanged.
pub(super) fn to_partwise(text: &str) -> Result<String, String> {
    if !text.contains("<score-timewise") {
        return Ok(text.to_string());
    }
    let document = parse(text)?;
    let root = document.root_element();
    // The parts in the order their music first appears, each with the
    // measures written out under it.
    let mut ids: Vec<&str> = Vec::new();
    let mut parts: Vec<String> = Vec::new();
    for measure in root.children().filter(|node| node.has_tag_name("measure")) {
        for part in measure.children().filter(|node| node.has_tag_name("part")) {
            let id = part.attribute("id").unwrap_or_default();
            let index = match ids.iter().position(|known| *known == id) {
                Some(index) => index,
                None => {
                    ids.push(id);
                    parts.push(String::new());
                    parts.len() - 1
                }
            };
            // A part's children become a measure's, the measure's attributes
            // kept.
            let out = &mut parts[index];
            out.push_str("<measure");
            for attr in measure.attributes() {
                write_attr(out, attr);
            }
            out.push('>');
            for child in part.children() {
                write_node(out, child);
            }
            out.push_str("</measure>");
        }
    }
    // The header in place, the parts after it.
    let mut out = String::from("<score-partwise");
    for attr in root.attributes() {
        write_attr(&mut out, attr);
    }
    out.push('>');
    for child in root.children() {
        if !child.has_tag_name("measure") {
            write_node(&mut out, child);
        }
    }
    for (id, measures) in ids.iter().zip(&parts) {
        out.push_str("<part id=\"");
        escape(&mut out, id);
        out.push_str("\">");
        out.push_str(measures);
        out.push_str("</part>");
    }
    out.push_str("</score-partwise>");
    Ok(out)
}

/// Writes an attribute as ` name="value"`.
fn write_attr(out: &mut String, attr: roxmltree::Attribute<'_, '_>) {
    out.push(' ');
    out.push_str(attr.name());
    out.push_str("=\"");
    escape(out, attr.value());
    out.push('"');
}

/// Writes a node and everything under it as XML; comments and
/// instructions, which hold none of the music, are left out.
fn write_node(out: &mut String, node: Node<'_, '_>) {
    if node.is_element() {
        let tag = node.tag_name().name();
        out.push('<');
        out.push_str(tag);
        for attr in node.attributes() {
            write_attr(out, attr);
        }
        out.push('>');
        for child in node.children() {
            write_node(out, child);
        }
        out.push_str("</");
        out.push_str(tag);
        out.push('>');
    } else if node.is_text() {
        escape(out, node.text().unwrap_or_default());
    }
}

/// Writes text with the markup in it made safe again.
fn escape(out: &mut String, text: &str) {
    for char in text.chars() {
        match char {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            other => out.push(other),
        }
    }
}

fn child<'a, 'input>(node: Node<'a, 'input>, name: &str) -> Option<Node<'a, 'input>> {
    node.children().find(|child| child.has_tag_name(name))
}

fn text_at<'a>(node: Node<'a, '_>, names: &[&str]) -> Option<&'a str> {
    let node = names
        .iter()
        .try_fold(node, |node, name| child(node, name))?;
    node.text().map(str::trim).filter(|text| !text.is_empty())
}

fn number<T: std::str::FromStr>(node: Node<'_, '_>, names: &[&str]) -> Option<T> {
    text_at(node, names)?.parse().ok()
}

fn step_class(step: &str) -> Option<i32> {
    Some(match step {
        "C" => 0,
        "D" => 2,
        "E" => 4,
        "F" => 5,
        "G" => 7,
        "A" => 9,
        "B" => 11,
        _ => return None,
    })
}

fn extras(text: &str) -> Extras {
    let mut extras = Extras::default();
    let Ok(document) = parse(text) else {
        return extras;
    };
    let root = document.root_element();
    for part in root
        .descendants()
        .filter(|node| node.has_tag_name("score-part"))
    {
        if let Some(id) = part.attribute("id")
            && number::<u8>(part, &["midi-instrument", "midi-channel"]) == Some(10)
        {
            extras.drums.insert(id.to_string());
        }
    }
    for part in root.children().filter(|node| node.has_tag_name("part")) {
        let Some(id) = part.attribute("id") else {
            continue;
        };
        let measures = part.children().filter(|node| node.has_tag_name("measure"));
        for (index, measure) in measures.enumerate() {
            for details in measure
                .descendants()
                .filter(|node| node.has_tag_name("staff-details"))
            {
                let staff = details
                    .attribute("number")
                    .and_then(|n| n.parse::<usize>().ok())
                    .unwrap_or(1);
                let mut strings: Vec<(i32, i32)> = details
                    .children()
                    .filter(|node| node.has_tag_name("staff-tuning"))
                    .filter_map(|tuning| {
                        let line = tuning.attribute("line")?.parse().ok()?;
                        let class = step_class(text_at(tuning, &["tuning-step"])?)?;
                        let alter = number::<f64>(tuning, &["tuning-alter"])
                            .unwrap_or(0.0)
                            .round() as i32;
                        let octave: i32 = number(tuning, &["tuning-octave"])?;
                        Some((line, (octave + 1) * 12 + class + alter))
                    })
                    .collect();
                strings.sort();
                if !strings.is_empty() {
                    extras.tuning.insert(
                        (id.to_string(), staff.max(1)),
                        strings.into_iter().map(|(_, midi)| midi).collect(),
                    );
                }
            }
            if let Some(mark) = measure
                .descendants()
                .find(|node| node.has_tag_name("rehearsal"))
                .and_then(|node| node.text())
                .map(str::trim)
                .filter(|text| !text.is_empty())
            {
                extras
                    .markers
                    .insert((id.to_string(), index), mark.to_string());
            }
        }
    }
    extras
}

pub(super) fn read(text: &str) -> Result<Imported, String> {
    let score = from_musicxml(text).map_err(|err| format!("the MusicXML does not read: {err}"))?;
    super::stream::read(&score, &extras(text))
}
