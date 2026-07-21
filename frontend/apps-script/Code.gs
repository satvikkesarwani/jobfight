/**
 * JobFight — Early Access lead collector (Google Apps Script Web App).
 *
 * This receives POSTs from the website form and appends each lead as a row to
 * the "JobFight — Early Access Leads" sheet.
 *
 * SETUP (2 minutes):
 *  1. Open the leads sheet:
 *     https://docs.google.com/spreadsheets/d/1J2jiSgNv2FN7L01x-FQ7deN14XuzklCm1PIgEYyQE7c
 *  2. Extensions → Apps Script. Delete anything there, paste THIS file.
 *  3. Deploy → New deployment → type "Web app".
 *       Execute as: Me   |   Who has access: Anyone
 *     Deploy, authorise, and copy the /exec Web App URL.
 *  4. Paste that URL into frontend/src/config.ts  → LEADS_ENDPOINT.
 */

var SHEET_ID = '1J2jiSgNv2FN7L01x-FQ7deN14XuzklCm1PIgEYyQE7c'
var SHEET_NAME = 'Leads'

function doPost(e) {
  try {
    var data = JSON.parse(e.postData.contents)
    var ss = SpreadsheetApp.openById(SHEET_ID)
    var sheet = ss.getSheetByName(SHEET_NAME)
    // Auto-create the Leads tab with headers if it doesn't exist yet
    if (!sheet) {
      sheet = ss.insertSheet(SHEET_NAME)
      sheet.appendRow(['Timestamp', 'Email', 'Roles', 'Location', 'Source'])
    }
    sheet.appendRow([
      new Date(),
      data.email || '',
      data.roles || '',
      data.location || '',
      data.source || 'website',
    ])
    return ContentService
      .createTextOutput(JSON.stringify({ ok: true }))
      .setMimeType(ContentService.MimeType.JSON)
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: String(err) }))
      .setMimeType(ContentService.MimeType.JSON)
  }
}

function doGet() {
  return ContentService.createTextOutput('JobFight leads endpoint is live.')
}
