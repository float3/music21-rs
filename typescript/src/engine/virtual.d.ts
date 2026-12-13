/** The engine's .wasm file in base64, from `vite.config.ts`. */
declare module 'virtual:engine-bytes' {
    const wasm: string;
    export default wasm;
}
