/** A class whose prototype can be read, whatever its constructor takes. */
type AnyClass<T> = abstract new (...args: any[]) => T;

/**
 * Puts the members `Replacement` declares on `Original` itself, so that every
 * instance has them, those music21j makes included. `Replacement` extends
 * `Original` only for the types: `super` in it would find itself.
 */
export function replaceMembers<T>(Original: AnyClass<T>, Replacement: AnyClass<T>): void {
    const { constructor, ...members } = Object.getOwnPropertyDescriptors(Replacement.prototype);
    Object.defineProperties(Original.prototype, members);
}
