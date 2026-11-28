export function route() {
  const [raw, queryString] = (location.hash.slice(1) || 'cases').split('?');
  const [key, id] = raw.split('/');
  const query = Object.fromEntries(new URLSearchParams(queryString || ''));
  return {key, id: Number(id) || 0, query};
}
export function go(to) {
  location.hash = to;
}
