// typage (age-encryption), the parts inspection-key.ts uses. In a module of its own so that it loads, as one small
// chunk, only when a key is made, a post-quantum key is used, or a report sealed with age is opened.
export { Decrypter, generateHybridIdentity, identityToRecipient } from "age-encryption";
