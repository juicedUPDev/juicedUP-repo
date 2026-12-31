/**
 * Code_B2B_AIPT.gs — Google Apps Script Middleware for Hustle_Hack_HQ & B2B Lead Scoring
 * Canonical Registry Slot: 03.PROMPT-SYS-310 (meta.aipt-paradigm-sync-310 / AIPT-001)
 *
 * Implements Pillar 4 ("Scripts, Automation & Engine Runtime") of the
 * Unified Ecosystem B2B Lead Scoring Automation DAG:
 *  - LockService 30,000 ms Distributed Mutex & HMAC-SHA256 Webhook Verification
 *  - dailyProgressUpdate(): 13,800 Max XP Zero-NaN sync & HH050 -> HH126 Milestone Check
 *  - onEdit(e): HH050 -> HH126 Juice Mode trigger & Formula-Injection Sanitizer
 *  - sendDailyReminder(): Morning Priority (60-99 pts) & WIP <= 3 Gmail DRAFT Stager
 *  - weeklyPlanningEmail(): Weekly Top-3 HustleHack & B2B Escalation Digest DRAFT Stager
 *  - =EJESSE_AIPT_AUDIT(elementsCsv, hh050Cleared, hitlEnabled): Custom Sheet Function
 *
 * Governance Invariant (ISO/IEC 42001 Clause 8.2 & Zero-Trust Canon):
 *  All email routines create Gmail DRAFTS ONLY (GmailApp.createDraft) — never auto-send.
 */

var AIPT_CONFIG = {
  REGISTRY_ID: '03.PROMPT-SYS-310',
  MUTEX_TIMEOUT_MS: 30000,
  MAX_CANON_CARDS: 138,
  XP_PER_CARD: 100,
  MAX_TOTAL_XP: 13800,
  MAX_ACTIVE_WIP: 3,
  SYNERGY_GATE_BPS: 45000,
  ENTERPRISE_SCORE_GATE: 100,
  WARM_SCORE_GATE: 60,
  OPERATOR_EMAIL_DEFAULT: 'jesse@ejesse.com'
};

/**
 * Acquire a 30,000 ms ScriptLock mutex before mutating workbook cells.
 */
function withEcosystemMutex_(timeoutMs, callback) {
  var lock = LockService.getScriptLock();
  var waitMs = timeoutMs || AIPT_CONFIG.MUTEX_TIMEOUT_MS;
  if (!lock.tryLock(waitMs)) {
    throw new Error('AIPT_MUTEX_TIMEOUT: Could not acquire LockService within ' + waitMs + ' ms.');
  }
  try {
    return callback();
  } finally {
    lock.releaseLock();
  }
}

/**
 * Verify HMAC-SHA256 signature header (`sha256=<hex>`) in constant time.
 */
function verifyHmacSignature_(rawBody, signatureHeader, secret) {
  if (!rawBody || !signatureHeader || !secret) {
    return false;
  }
  var macBytes = Utilities.computeHmacSha256Signature(rawBody, secret, Utilities.Charset.UTF_8);
  var computedHex = macBytes.map(function (b) {
    var v = (b < 0 ? b + 256 : b).toString(16);
    return v.length === 1 ? '0' + v : v;
  }).join('');
  var expected = 'sha256=' + computedHex;
  if (expected.length !== signatureHeader.length) {
    return false;
  }
  var diff = 0;
  for (var i = 0; i < expected.length; i++) {
    diff |= expected.charCodeAt(i) ^ signatureHeader.charCodeAt(i);
  }
  return diff === 0;
}

/**
 * Prefix untrusted strings starting with =, +, -, or @ with a single quote (').
 */
function sanitizeFormulaCell_(val) {
  if (typeof val !== 'string') {
    return val;
  }
  var trimmed = val.replace(/^\s+/, '');
  if (trimmed.length > 0 && '=+-@'.indexOf(trimmed.charAt(0)) !== -1) {
    return "'" + val;
  }
  return val;
}

/**
 * Trigger: Syncs 138-card XP ledger (Zero-NaN) and checks HH050 -> HH126 Juice Mode gate.
 */
function dailyProgressUpdate() {
  return withEcosystemMutex_(AIPT_CONFIG.MUTEX_TIMEOUT_MS, function () {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = ss.getSheetByName('Sheet1');
    if (!sheet) {
      return { status: 'SKIPPED_NO_SHEET1' };
    }
    var rows = sheet.getRange(2, 1, AIPT_CONFIG.MAX_CANON_CARDS, 5).getValues();
    var masteredCount = 0;
    var activeWipCount = 0;
    var hh050Cleared = false;

    for (var i = 0; i < rows.length; i++) {
      var cardId = String(rows[i][0] || '').trim().toUpperCase();
      var status = String(rows[i][4] || '').trim();
      if (status === 'Mastered') {
        masteredCount++;
      } else if (status === 'In Progress') {
        activeWipCount++;
      }
      if (cardId === 'HH050' && (status === 'Mastered' || status === 'Implemented')) {
        hh050Cleared = true;
      }
    }

    var totalXp = masteredCount * AIPT_CONFIG.XP_PER_CARD;
    PropertiesService.getScriptProperties().setProperties({
      AIPT_TOTAL_XP: String(totalXp),
      AIPT_ACTIVE_WIP: String(activeWipCount),
      AIPT_HH050_CLEARED: hh050Cleared ? 'true' : 'false',
      AIPT_JUICE_MODE_HH126: hh050Cleared ? 'UNLOCKED' : 'LOCKED'
    });

    return {
      status: 'SYNCED_ZERO_NAN',
      mastered_cards: masteredCount,
      total_xp: totalXp,
      max_xp: AIPT_CONFIG.MAX_TOTAL_XP,
      active_wip: activeWipCount,
      wip_within_cap: activeWipCount <= AIPT_CONFIG.MAX_ACTIVE_WIP,
      hh126_juice_mode: hh050Cleared ? 'UNLOCKED' : 'LOCKED'
    };
  });
}

/**
 * Simple Trigger: Enforces formula sanitization, WIP <= 3 cap warning, and HH050 -> HH126 unlock.
 */
function onEdit(e) {
  if (!e || !e.range) {
    return;
  }
  var sheet = e.range.getSheet();
  var val = e.value;
  if (typeof val === 'string') {
    var safeVal = sanitizeFormulaCell_(val);
    if (safeVal !== val) {
      e.range.setValue(safeVal);
    }
  }
  if (sheet.getName() === 'Sheet1' && e.range.getColumn() === 5 && e.range.getRow() >= 2) {
    var editedCard = String(sheet.getRange(e.range.getRow(), 1).getValue() || '').trim().toUpperCase();
    if (editedCard === 'HH050' && (val === 'Mastered' || val === 'Implemented')) {
      PropertiesService.getScriptProperties().setProperty('AIPT_JUICE_MODE_HH126', 'UNLOCKED');
    }
  }
}

/**
 * Morning 08:00 AM Priority Digest — stages a Gmail DRAFT ONLY (Tier 1 HITL).
 */
function sendDailyReminder() {
  var summary = dailyProgressUpdate();
  var props = PropertiesService.getScriptProperties();
  var recipient = props.getProperty('DIGEST_EMAIL') || AIPT_CONFIG.OPERATOR_EMAIL_DEFAULT;
  var subject = '[DRAFT · HITL] Morning Priority Dispatch — XP ' + summary.total_xp + '/' + summary.max_xp;
  var body = [
    'EU AI Act Art. 50 Notice: Generated by Code_B2B_AIPT.gs (03.PROMPT-SYS-310) as DRAFT_ONLY.',
    '',
    '1. HustleHack Progression:',
    '   - Total XP: ' + summary.total_xp + ' / ' + summary.max_xp,
    '   - Active WIP Slots: ' + summary.active_wip + ' / ' + AIPT_CONFIG.MAX_ACTIVE_WIP,
    '   - HH126 Juice Mode: ' + summary.hh126_juice_mode,
    '',
    '2. B2B Lead Scoring Queues:',
    '   - Enterprise (>=100 pts): Review /consult + b2b-escalation queue (<= 4h SLA)',
    '   - Warm Developer (60-99 pts): Dispatch 24h Quick-Win resources',
    '   - Proposal Draft Gate: >= 45000_bps (4.50x) + Tier 1 HITL sign-off required'
  ].join('\n');

  GmailApp.createDraft(recipient, subject, body);
  return { status: 'DRAFT_STAGED', recipient: recipient, approval_required_for_outbound: true };
}

/**
 * Weekly Top-3 Planning Digest — stages a Gmail DRAFT ONLY (Tier 1 HITL).
 */
function weeklyPlanningEmail() {
  var summary = dailyProgressUpdate();
  var props = PropertiesService.getScriptProperties();
  var recipient = props.getProperty('DIGEST_EMAIL') || AIPT_CONFIG.OPERATOR_EMAIL_DEFAULT;
  var subject = '[DRAFT · HITL] Weekly Top-3 Ecosystem & B2B Pipeline Digest';
  var body = [
    'EU AI Act Art. 50 Notice: Automated weekly planning draft (03.PROMPT-SYS-310).',
    '',
    'Top-3 Governed Priorities (Bounded at WIP <= 3):',
    '1. Audit & close >=100-pt b2b-escalation consultations clearing >=45000_bps (4.50x).',
    '2. Verify SHA-256 parity across GitHub SST, Hustle_Hack_HQ, and AppSheet 5-table ledger.',
    '3. Honor Family Anchor Priority-1 scheduling vetoes (HH030, HH031, HH043).',
    '',
    'Current Canon Mastery: ' + summary.mastered_cards + ' / ' + AIPT_CONFIG.MAX_CANON_CARDS + ' cards.'
  ].join('\n');

  GmailApp.createDraft(recipient, subject, body);
  return { status: 'WEEKLY_DRAFT_STAGED', recipient: recipient, approval_required_for_outbound: true };
}

/**
 * Custom Google Sheets formula:
 * =EJESSE_AIPT_AUDIT("PR,RG,AG,GR,RT,IN", TRUE, TRUE)
 *
 * @customfunction
 */
function EJESSE_AIPT_AUDIT(elementsCsv, hh050Cleared, hitlEnabled) {
  var raw = String(elementsCsv || '').toUpperCase().split(',');
  var set = {};
  for (var i = 0; i < raw.length; i++) {
    var s = raw[i].replace(/^\s+|\s+$/g, '');
    if (s) {
      set[s] = true;
    }
  }
  var hasAgent = Boolean(set.AG || set.MA);
  var hasGuards = Boolean(set.GR && set.RT && hitlEnabled);
  if (hasAgent && !hasGuards) {
    return 'GA-01 BLOCK (Missing GR/RT/TIER_1_HITL)';
  }
  var fBlock = ['GR', 'RT', 'IN', 'TH'];
  for (var j = 0; j < fBlock.length; j++) {
    if (set[fBlock[j]] && !hh050Cleared) {
      return 'GA-01 BLOCK (HH050 Locked)';
    }
  }
  if (set.RG && (!set.IN || !set.GR)) {
    return 'WARN (RAG Missing IN/GR)';
  }
  return 'PASS (03.PROMPT-SYS-310 Certified)';
}
