/** What the address has after the #, decoded, or "" when it is not valid percent-encoding: a link cut off in the middle
 *  of a character makes decodeURIComponent throw, and the page would stay blank. */
export function hashText(): string {
  try {
    return decodeURIComponent(location.hash.slice(1));
  } catch {
    return "";
  }
}
