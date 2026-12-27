// A spreadsheet runs text that starts like a formula, and a web page could contain one on purpose.
// Signed numbers and phone numbers, such as -5 or +91 20 5550, stay as they are.
const isFormula = (value) => /^[=@\t\r]/.test(value) || (/^[+-]/.test(value) && !/^[+-][\d\s.,()%-]*$/.test(value));

const cell = (value) => {
  const safe = isFormula(value) ? `'${value}` : value;
  return /[",\r\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
};

// The mark at the start lets Excel show symbols such as ₹ and é correctly.
export const toCsv = (rows) => '\ufeff' + rows.map((row) => row.map(cell).join(',') + '\r\n').join('');
