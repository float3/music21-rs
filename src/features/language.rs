//! Which language a text is in, by the letters that follow each pair of
//! letters: music21's `text.LanguageDetector` and `text.Trigram`.
//!
//! Each language is known by a long text in it, the excerpts music21
//! carries from Project Gutenberg (in `src/features/language/`, as music21
//! has them). A text is compared with each by how alike their counts of
//! letter-after-two-letters are, and is in the language it is most like.
//!
//! A [`Trigram`] needs none of that and is always here; the excerpts, and
//! what reads a text against them, come with the `language-detection`
//! feature.

use std::collections::HashMap;
#[cfg(feature = "language-detection")]
use std::sync::OnceLock;

use crate::defaults::FloatType;
use crate::error::{Error, Result};

/// The languages known, in music21's order: English, French, Italian,
/// German, Chinese, Latin and Dutch.
pub const LANGUAGE_CODES: [&str; 7] = ["en", "fr", "it", "de", "cn", "la", "nl"];

/// The name of each language music21 knows, by its code.
pub fn language_name(code: &str) -> Option<&'static str> {
    Some(match code {
        "en" => "English",
        "fr" => "French",
        "it" => "Italian",
        "de" => "German",
        "cn" => "Chinese",
        "la" => "Latin",
        "nl" => "Dutch",
        _ => return None,
    })
}

#[cfg(feature = "language-detection")]
fn excerpt(code: &str) -> &'static str {
    match code {
        "en" => include_str!("language/en.txt"),
        "fr" => include_str!("language/fr.txt"),
        "it" => include_str!("language/it.txt"),
        "de" => include_str!("language/de.txt"),
        "cn" => include_str!("language/cn.txt"),
        "la" => include_str!("language/la.txt"),
        _ => include_str!("language/nl.txt"),
    }
}

/// How often each letter follows each pair of letters in a text: music21's
/// `Trigram`.
///
/// Two trigrams are equal when they hold the same counts, whatever order the
/// letters were seen in, as two of music21's tables are.
#[derive(Clone, Debug, Default)]
pub struct Trigram {
    /// Each pair's following letters, in the order they were first seen
    /// after it, as music21's dicts keep them: a draw from them follows
    /// that order.
    counts: HashMap<(char, char), Vec<(char, u64)>>,
    /// The pairs in the order they were first seen, as music21's table
    /// keeps its keys.
    pairs: Vec<(char, char)>,
    length: FloatType,
}

impl PartialEq for Trigram {
    fn eq(&self, other: &Self) -> bool {
        // The same pairs, each followed by the same letters as often.
        self.counts.len() == other.counts.len()
            && self.counts.iter().all(|(pair, ours)| {
                other.counts.get(pair).is_some_and(|theirs| {
                    ours.len() == theirs.len() && ours.iter().all(|letter| theirs.contains(letter))
                })
            })
    }
}

impl Trigram {
    /// The trigrams of a text, letter by letter, starting after two spaces.
    pub fn from_text(text: &str) -> Self {
        Self::counted(text.chars())
    }

    /// The trigrams of a list of words, each stripped and followed by a
    /// space: how music21 reads its excerpts.
    pub fn from_words<'a>(words: impl IntoIterator<Item = &'a str>) -> Self {
        Self::counted(
            words
                .into_iter()
                .flat_map(|word| word.trim().chars().chain(std::iter::once(' '))),
        )
    }

    fn counted(letters: impl Iterator<Item = char>) -> Self {
        let mut trigram = Self::default();
        trigram.count(letters);
        trigram
    }

    /// Counts a text's trigrams into these, starting after two spaces
    /// again: music21's `parseExcerpt` on a string.
    pub fn add_text(&mut self, text: &str) {
        self.count(text.chars());
    }

    /// Counts a list of words into these, each stripped and followed by a
    /// space: music21's `parseExcerpt` on a list.
    pub fn add_words<'a>(&mut self, words: impl IntoIterator<Item = &'a str>) {
        self.count(
            words
                .into_iter()
                .flat_map(|word| word.trim().chars().chain(std::iter::once(' '))),
        );
    }

    fn count(&mut self, letters: impl Iterator<Item = char>) {
        let mut pair = (' ', ' ');
        for letter in letters {
            if !self.counts.contains_key(&pair) {
                self.pairs.push(pair);
            }
            let followers = self.counts.entry(pair).or_default();
            match followers.iter_mut().find(|(seen, _)| *seen == letter) {
                Some((_, count)) => *count += 1,
                None => followers.push((letter, 1)),
            }
            pair = (pair.1, letter);
        }
        let total: u64 = self
            .counts
            .values()
            .flatten()
            .map(|(_, count)| count * count)
            .sum();
        // Python's `total ** 0.5`.
        self.length = (total as FloatType).powf(0.5);
    }

    /// The square root of the sum of every count squared: music21's
    /// `length`.
    pub fn length(&self) -> FloatType {
        self.length
    }

    /// How alike two texts' trigrams are, from nought to one: the cosine of
    /// their counts, music21's `similarity`.
    pub fn similarity(&self, other: &Trigram) -> FloatType {
        let mut total: u64 = 0;
        for (pair, ours) in &self.counts {
            if let Some(theirs) = other.counts.get(pair) {
                for (letter, count) in ours {
                    if let Some((_, their)) = theirs.iter().find(|(seen, _)| seen == letter) {
                        total += count * their;
                    }
                }
            }
        }
        total as FloatType / (self.length * other.length)
    }

    /// One less [`Self::similarity`]: music21's `-`.
    pub fn distance(&self, other: &Trigram) -> FloatType {
        1.0 - self.similarity(other)
    }

    /// Every pair seen, in the order first seen, with the letters seen
    /// after it: music21's `lut`.
    pub fn table(&self) -> impl Iterator<Item = ((char, char), &[(char, u64)])> {
        self.pairs.iter().map(|pair| (*pair, self.followers(*pair)))
    }

    /// The letters seen after a pair, each with how often, in the order
    /// they were first seen: one entry of music21's `lut`.
    pub fn followers(&self, pair: (char, char)) -> &[(char, u64)] {
        self.counts.get(&pair).map_or(&[], Vec::as_slice)
    }

    /// A letter likely to follow a pair: music21's `likely`, with the draw
    /// left to `choose`. Each letter is counted as often as it was seen, in
    /// the order they were first seen, and `choose` is given how many that
    /// makes and answers the index of one, as Python's `random.choice` draws
    /// from music21's string of them. A pair never seen answers a space.
    ///
    /// # Errors
    ///
    /// An index from `choose` past the last letter.
    ///
    /// ```
    /// use music21::features::language::Trigram;
    ///
    /// let trigram = Trigram::from_text("abab");
    /// assert_eq!(trigram.likely_by(('a', 'b'), |_| 0).unwrap(), 'a');
    /// assert_eq!(trigram.likely_by(('x', 'y'), |_| 0).unwrap(), ' ');
    /// ```
    pub fn likely_by(
        &self,
        pair: (char, char),
        choose: impl FnOnce(usize) -> usize,
    ) -> Result<char> {
        let followers = self.followers(pair);
        if followers.is_empty() {
            return Ok(' ');
        }

        // Walk the letters, each as many times as it was seen, to the one
        // at the chosen index.
        let total: u64 = followers.iter().map(|(_, count)| count).sum();
        let index = choose(total as usize) as u64;
        let mut before = 0;
        for (letter, count) in followers {
            before += count;
            if index < before {
                return Ok(*letter);
            }
        }
        Err(Error::Text(format!("no letter {index} of {total}")))
    }

    /// Made-up words in the manner of the counted text: music21's
    /// `makeWords`, with each letter drawn by [`Self::likely_by`]'s `choose`.
    /// It starts after two spaces and stops once `count` spaces or tabs have
    /// been drawn, so, as in music21, a text whose letters can follow one
    /// another round a loop with no space in it can go on for ever.
    ///
    /// # Errors
    ///
    /// An index from `choose` past the last letter.
    pub fn make_words_by(
        &self,
        count: usize,
        mut choose: impl FnMut(usize) -> usize,
    ) -> Result<String> {
        let mut text = String::new();
        let mut pair = (' ', ' ');
        let mut left = count;
        while left > 0 {
            let letter = self.likely_by(pair, &mut choose)?;
            text.push(letter);
            pair = (pair.1, letter);
            if matches!(letter, ' ' | '\t') {
                left -= 1;
            }
        }
        Ok(text)
    }
}

/// The trigrams of each language's excerpt, read once.
#[cfg(feature = "language-detection")]
fn known() -> &'static [Trigram; 7] {
    static KNOWN: OnceLock<[Trigram; 7]> = OnceLock::new();
    KNOWN.get_or_init(|| {
        LANGUAGE_CODES.map(|code| Trigram::from_words(excerpt(code).split_whitespace()))
    })
}

/// The trigrams of a language's excerpt, by its code: what music21's
/// `LanguageDetector.trigrams` holds.
///
/// ```
/// use music21::features::language::known_trigram;
///
/// let french = known_trigram("fr").expect("music21 knows French");
/// let italian = known_trigram("it").expect("music21 knows Italian");
/// assert!((0.50..0.55).contains(&french.distance(italian)));
/// assert!(known_trigram("xx").is_none());
/// ```
#[cfg(feature = "language-detection")]
pub fn known_trigram(code: &str) -> Option<&'static Trigram> {
    let at = LANGUAGE_CODES.iter().position(|known| *known == code)?;
    Some(&known()[at])
}

/// The language a text is most like, by its code, or nothing for an empty
/// text or one like none of them: music21's
/// `LanguageDetector.mostLikelyLanguage`. Where two are as alike, the first
/// of [`LANGUAGE_CODES`] wins.
///
/// ```
/// use music21::features::language::most_likely_language;
///
/// let text = "Ich habe ein Buch, und ich gehe nach Hause mit meinem Bruder.";
/// assert_eq!(most_likely_language(text), Some("de"));
/// assert_eq!(most_likely_language(""), None);
/// ```
#[cfg(feature = "language-detection")]
pub fn most_likely_language(text: &str) -> Option<&'static str> {
    if text.is_empty() {
        return None;
    }
    let trigram = Trigram::from_text(text);
    let mut best = None;
    let mut least = 1.0;
    for (code, known) in LANGUAGE_CODES.iter().zip(known()) {
        let distance = known.distance(&trigram);
        if distance < least {
            best = Some(*code);
            least = distance;
        }
    }
    best
}

/// The language a text is most like, as one more than its place in
/// [`LANGUAGE_CODES`], or nought for an empty text: music21's
/// `mostLikelyLanguageNumeric`.
///
/// # Errors
///
/// A text like none of the languages, which music21 refuses.
#[cfg(feature = "language-detection")]
pub fn most_likely_language_numeric(text: &str) -> Result<usize> {
    if text.is_empty() {
        return Ok(0);
    }
    let code = most_likely_language(text).ok_or_else(|| {
        Error::Text("got a language that was not in the codes; should not happen".to_string())
    })?;
    Ok(LANGUAGE_CODES
        .iter()
        .position(|known| *known == code)
        .map_or(0, |at| at + 1))
}

#[cfg(test)]
mod tests {
    use super::Trigram;

    /// Captured from music21 with `random.choice` replaced by
    /// `seq[len(seq) * 3 // 7]`, which is what `choose` does here.
    #[test]
    fn made_up_words_draw_letters_in_first_seen_order() {
        let choose = |count: usize| count * 3 / 7;
        let text = Trigram::from_text("the cat sat on the mat, and the hat sat on the cat.");
        assert_eq!(
            text.make_words_by(6, choose).unwrap(),
            "the cat sat sat sat sat "
        );
        assert_eq!(text.likely_by(('t', 'h'), choose).unwrap(), 'e');
        assert_eq!(text.likely_by(('z', 'z'), choose).unwrap(), ' ');

        let words = Trigram::from_words(["the cat", "sat on", "the mat"]);
        assert_eq!(words.make_words_by(4, choose).unwrap(), "the cat sat sat ");
    }

    /// music21's `Trigram('abab ba').lut`, in its order.
    #[test]
    fn the_table_keeps_music21s_order() {
        let text = Trigram::from_text("abab ba");
        let table: Vec<_> = text
            .table()
            .map(|(pair, followers)| (pair, followers.to_vec()))
            .collect();
        assert_eq!(
            table,
            [
                ((' ', ' '), vec![('a', 1)]),
                ((' ', 'a'), vec![('b', 1)]),
                (('a', 'b'), vec![('a', 1), (' ', 1)]),
                (('b', 'a'), vec![('b', 1)]),
                (('b', ' '), vec![('b', 1)]),
                ((' ', 'b'), vec![('a', 1)]),
            ]
        );
    }

    #[test]
    fn trigrams_of_the_same_counts_are_equal_whatever_their_order() {
        let mut first = Trigram::from_text("ab");
        first.add_text("ac");
        let mut second = Trigram::from_text("ac");
        second.add_text("ab");
        assert_eq!(first, second);
        assert_ne!(first, Trigram::from_text("ab"));
    }

    #[test]
    fn a_draw_past_the_last_letter_is_refused() {
        let text = Trigram::from_text("ab");
        assert!(text.likely_by((' ', ' '), |count| count).is_err());
    }

    /// music21's `parseExcerpt` counts into what is there, starting after
    /// two spaces again.
    #[test]
    fn a_text_counted_twice_counts_double() {
        let once = Trigram::from_text("abc");
        let mut twice = Trigram::from_text("abc");
        twice.add_text("abc");
        assert_eq!(twice.length(), 2.0 * once.length());
        assert!((twice.similarity(&once) - 1.0).abs() < 1e-12);

        let mut words = Trigram::default();
        words.add_words([" ab ", "c"]);
        assert_eq!(words, Trigram::from_words(["ab", "c"]));
    }
}
