/**
 * Fifth Year Clinical & Academic Assistant (@khCCCbot) — 24/7 Serverless Google Apps Script
 * Hardened, production-grade handler with LockService concurrency safety, Gemini retries,
 * individual requirements tracking, Treatment Plan auto-sync, album caching, and 20MB file guard.
 *
 * Required Script Properties (Project Settings -> Script Properties):
 *   TELEGRAM_BOT_TOKEN
 *   GEMINI_API_KEY
 *   KARIM_TELEGRAM_ID
 *   HUSSEIN_TELEGRAM_ID
 */

const REGISTRY = {
  dashboardId: "1oHDi3bq23LEQ_L8rx9xhyVR-OGbyOe841lf1C9trJVQ",
  cccTrackerId: "1-cKwAkVnmQLK1yqrhWqDwn8yWbQtG6wGB_amn1u_KA0",
  karimTrackerId: "1QdHzXAQAv6ycKOP4BR7EggM445ZPsqmR_XOtJJtB5ec",
  husseinTrackerId: "1FZR90q6iwQRD_41pJwwp-4GlUn3aWIiR_iZmZMvJHo4",
  destinations: {
    ccc_preop: "1J2HMKlHJoNjYC8OJDMRiQQKdLQK8LZDJ",
    ccc_sessions: "1XmMT-fGkg-BeHxLuVXREy3AMQkipwSbR",
    ccc_cbct: "1SsBEr39MxSZ4ua9koHN5_9QA6ZQx9Pzd",
    karim_portfolio: {
      quizzes_exams: "1zo440ZvDfWFX5Z4Sz1omIQTlQDIDl7Dz",
      marks_grades: "1rvDPkdcmadQVBMqWSZxsu96UPB8jDATD",
      presentations: "1rsJ-R842GOS3Qdl-noRJg2taZpygvgDl",
      certificates_other: "11IFNsS4vA_so4cJxOGBCL9vFOsK0gP-X"
    },
    hussein_portfolio: {
      quizzes_exams: "1ktQbMnEKV5Ym3gSzQVvEboOukCQdOE4k",
      marks_grades: "1NysXji_wHdgddZLoaybiurq3wusM2MIk",
      presentations: "121GQaZZcz_BswmhJYihvpZijv97wKlqT",
      certificates_other: "1lFqE7YdspDA9cHaGRfmmtPb4R30qr7A-"
    },
    extras: {
      to_be_sorted: "1VwwvBOuQt_Z4W2Y9B0IyTAIvBDbpdXTV",
      quizzes_announcements: "1xY8jmsfgNgruq4TEbIDaX7Vr5zHnTtzy",
      schedules_dates: "1YUVH6l1g14FZgKIvc3x5ZYoJYTZmwjQ7",
      general_info: "1c0rp5iA5VbYGq-qqol-x3AGaUC2Ud24w"
    }
  }
};

function getProp(key) {
  return PropertiesService.getScriptProperties().getProperty(key) || "";
}

function getStudentForUserId(userId) {
  const uid = String(userId);
  if (uid === getProp("KARIM_TELEGRAM_ID")) return "Karim";
  if (uid === getProp("HUSSEIN_TELEGRAM_ID")) return "Hussein";
  return null;
}

function doGet() {
  return ContentService.createTextOutput("Fifth Year @khCCCbot is online (Google Apps Script).");
}

function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents) {
      return ContentService.createTextOutput("OK");
    }
    const update = JSON.parse(e.postData.contents);
    const cache = CacheService.getScriptCache();
    const updKey = "upd_" + update.update_id;
    if (cache.get(updKey)) {
      return ContentService.createTextOutput("OK");
    }
    cache.put(updKey, "1", 3600);

    if (update.callback_query) {
      handleCallback(update.callback_query);
    } else if (update.message) {
      handleMessage(update.message);
    }
  } catch (err) {
    console.error("doPost error:", err);
  }
  return ContentService.createTextOutput("OK");
}

function tgApi(method, payload) {
  const token = getProp("TELEGRAM_BOT_TOKEN");
  const url = "https://api.telegram.org/bot" + token + "/" + method;
  const res = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    payload: JSON.stringify(payload),
    muteHttpExceptions: true
  });
  return JSON.parse(res.getContentText());
}

function sendTyping(chatId) {
  try {
    tgApi("sendChatAction", { chat_id: chatId, action: "typing" });
  } catch (_) {}
}

function sendMsg(chatId, text, replyMarkup) {
  const payload = { chat_id: chatId, text: text };
  if (replyMarkup) payload.reply_markup = replyMarkup;
  return tgApi("sendMessage", payload);
}

function handleMessage(msg) {
  const userId = msg.from && msg.from.id;
  const chatId = msg.chat.id;
  const student = getStudentForUserId(userId);
  if (!student) {
    sendMsg(chatId, "Unauthorized account. Your Telegram ID is: " + userId);
    return;
  }

  if (msg.voice || msg.audio) {
    sendMsg(chatId, "Voice/audio notes aren't supported yet. Please send a short text message or photo/file with a caption.");
    return;
  }

  const text = (msg.text || msg.caption || "").trim();
  if (text === "/start" || text === "/help") {
    sendMsg(
      chatId,
      "Welcome, " + student + "! Fifth Year Assistant is online 24/7.\n\n" +
      "You can send:\n" +
      "• CCC updates: 'Karim did RCT on upper 4 today, signed'\n" +
      "• Individual requirements: 'I finished a Class II composite for my requirement, Dr. X signed'\n" +
      "• Photos/radiographs/CBCT (send as File for full RAW quality)\n" +
      "• Quizzes, grades, presentations, or exam dates\n" +
      "• Questions: 'Which completed treatments are still unsigned?'\n\n" +
      "Commands: /summary, /unsigned, /events, /status, /myid, /cancel"
    );
    return;
  }
  if (text === "/myid") {
    sendMsg(chatId, "Authenticated as " + student + " (Telegram ID: " + userId + ")");
    return;
  }
  if (text === "/status") {
    sendMsg(chatId, "Status: 24/7 Cloud Online (Google Apps Script)\nDrive & Sheets: Native Connected\nAI: gemini-2.5-flash");
    return;
  }
  if (text === "/cancel") {
    CacheService.getScriptCache().remove("pending_" + chatId);
    sendMsg(chatId, "Pending clarification cleared.");
    return;
  }
  if (text === "/summary") {
    sendTyping(chatId);
    sendMsg(chatId, getLiveSummary());
    return;
  }
  if (text === "/unsigned") {
    sendTyping(chatId);
    sendMsg(chatId, getUnsignedProcedures());
    return;
  }
  if (text === "/events") {
    sendTyping(chatId);
    sendMsg(chatId, getUpcomingEvents());
    return;
  }

  sendTyping(chatId);
  const fileInfo = extractTelegramFile(msg);
  const cache = CacheService.getScriptCache();

  // Album fast-path for media_group_id items without captions
  if (msg.media_group_id && !text && fileInfo) {
    Utilities.sleep(2000);
    const cachedGroupRaw = cache.get("mg_" + msg.media_group_id);
    if (cachedGroupRaw) {
      const grp = JSON.parse(cachedGroupRaw);
      const uploaded = uploadTelegramFileToDrive(fileInfo, grp.folderId);
      if (uploaded.error) {
        sendMsg(chatId, uploaded.error);
        return;
      }
      const recId = newRecordId("CCC");
      appendSystemIndex(recId, msg.message_id, grp.student, grp.destType, grp.folderId, uploaded.id, "Success", "Album: " + fileInfo.filename);
      sendMsg(chatId, "Added " + fileInfo.filename + " to " + grp.destLabel);
      return;
    }
  }

  let priorCtx = "";
  const pendingRaw = cache.get("pending_" + chatId);
  let activeFile = fileInfo;
  if (pendingRaw && !fileInfo) {
    const pending = JSON.parse(pendingRaw);
    priorCtx = "Original message: " + pending.originalText + "\nPrevious partial parse: " + JSON.stringify(pending.partialAction);
    activeFile = pending.fileInfo || null;
    cache.remove("pending_" + chatId);
  } else {
    const recent = cache.get("recent_" + chatId);
    if (recent) priorCtx = "Recent session in this chat: " + recent;
  }

  let action;
  try {
    action = classifyWithGemini(text, student, !!activeFile, activeFile ? activeFile.filename : "", priorCtx);
  } catch (err) {
    console.error("Gemini error:", err);
    sendMsg(chatId, "AI classification temporarily failed (" + err.message + "). Please try again in a few seconds.");
    return;
  }

  if (action.intent === "clarify") {
    cache.put("pending_" + chatId, JSON.stringify({
      originalText: text,
      fileInfo: activeFile,
      partialAction: action
    }), 1800);
    let markup = null;
    if (action.clarification_options && action.clarification_options.length) {
      markup = {
        inline_keyboard: action.clarification_options.slice(0, 4).map(opt => [{ text: opt, callback_data: "clarify:" + opt }])
      };
    }
    sendMsg(chatId, action.clarification_question || "Could you clarify?", markup);
    return;
  }

  executeAction(chatId, msg.message_id, msg.media_group_id, student, action, activeFile);
}

function handleCallback(query) {
  tgApi("answerCallbackQuery", { callback_query_id: query.id });
  const student = getStudentForUserId(query.from.id);
  if (!student) return;
  const chatId = query.message.chat.id;
  const cache = CacheService.getScriptCache();
  const pendingRaw = cache.get("pending_" + chatId);
  if (!pendingRaw) {
    sendMsg(chatId, "No pending clarification found.");
    return;
  }
  const pending = JSON.parse(pendingRaw);
  cache.remove("pending_" + chatId);
  const answer = query.data.replace(/^clarify:/, "");
  const priorCtx = "Original message: " + pending.originalText + "\nPrevious partial parse: " + JSON.stringify(pending.partialAction);

  sendTyping(chatId);
  const action = classifyWithGemini(answer, student, !!pending.fileInfo, pending.fileInfo ? pending.fileInfo.filename : "", priorCtx);

  if (action.intent === "clarify") {
    cache.put("pending_" + chatId, JSON.stringify({
      originalText: pending.originalText + " | " + answer,
      fileInfo: pending.fileInfo,
      partialAction: action
    }), 1800);
    let markup = null;
    if (action.clarification_options && action.clarification_options.length) {
      markup = {
        inline_keyboard: action.clarification_options.slice(0, 4).map(opt => [{ text: opt, callback_data: "clarify:" + opt }])
      };
    }
    sendMsg(chatId, action.clarification_question || "Could you clarify?", markup);
    return;
  }

  executeAction(chatId, query.message.message_id, null, student, action, pending.fileInfo);
}

function extractTelegramFile(msg) {
  if (msg.document) {
    return {
      fileId: msg.document.file_id,
      fileSize: msg.document.file_size || 0,
      filename: msg.document.file_name || ("doc_" + msg.message_id),
      isCompressedPhoto: false
    };
  }
  if (msg.photo && msg.photo.length) {
    const p = msg.photo[msg.photo.length - 1];
    return {
      fileId: p.file_id,
      fileSize: p.file_size || 0,
      filename: "photo_" + msg.message_id + ".jpg",
      isCompressedPhoto: true
    };
  }
  if (msg.video) {
    return {
      fileId: msg.video.file_id,
      fileSize: msg.video.file_size || 0,
      filename: msg.video.file_name || ("video_" + msg.message_id + ".mp4"),
      isCompressedPhoto: false
    };
  }
  return null;
}

function uploadTelegramFileToDrive(fileInfo, folderId) {
  if (fileInfo.fileSize && fileInfo.fileSize > 20 * 1024 * 1024) {
    return { error: "File exceeds Telegram's 20 MB bot download limit. Please upload large videos/CBCTs directly to Google Drive." };
  }
  const token = getProp("TELEGRAM_BOT_TOKEN");
  const meta = tgApi("getFile", { file_id: fileInfo.fileId });
  if (!meta || !meta.ok || !meta.result || !meta.result.file_path) {
    return { error: "Could not download file from Telegram (" + ((meta && meta.description) || "file too large or expired") + ")." };
  }
  const fileUrl = "https://api.telegram.org/file/bot" + token + "/" + meta.result.file_path;
  const blob = UrlFetchApp.fetch(fileUrl).getBlob().setName(fileInfo.filename);
  const folder = DriveApp.getFolderById(folderId);
  const created = folder.createFile(blob);
  return { id: created.getId(), url: created.getUrl() };
}

function executeAction(chatId, messageId, mediaGroupId, senderStudent, action, fileInfo) {
  const todayStr = action.date || Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyy-MM-dd");
  const recId = newRecordId("CCC");
  const cache = CacheService.getScriptCache();

  if (action.intent === "greeting_or_help") {
    sendMsg(chatId, "Hey " + senderStudent + "! Ready when you are.\nSend a CCC update, individual requirement, clinical photo/radiograph (as File), academic doc, or /summary.");
    return;
  }

  if (action.intent === "query_records") {
    const ctx = readRecordsContext();
    const ans = answerQueryWithGemini(action.query_question || "", ctx);
    sendMsg(chatId, ans);
    return;
  }

  if (action.intent === "update_signature") {
    const ok = updateSignatureInLog(action.tooth_area, action.procedure, action.supervisor);
    sendMsg(chatId, ok ? "Signature updated to Signed." : "No matching procedure found in Treatment Log.");
    return;
  }

  if (action.intent === "log_academic_event") {
    const ss = SpreadsheetApp.openById(REGISTRY.dashboardId);
    const sh = ss.getSheetByName("Academic Events");
    sh.appendRow([newRecordId("EVT"), todayStr, action.subject || "General", action.academic_event_type || "Announcement", action.academic_title || action.notes || "Event", action.student || "Both", "Upcoming", action.notes || ""]);
    sendMsg(chatId, "Academic event recorded: " + (action.academic_title || action.notes) + " (" + todayStr + ")");
    return;
  }

  let uploaded = null;
  let dest = null;
  if (fileInfo) {
    if (!action.destination) action.destination = "extras_to_be_sorted";
    dest = resolveDestinationFolder(action, todayStr);
    uploaded = uploadTelegramFileToDrive(fileInfo, dest.folderId);
    if (uploaded.error) {
      sendMsg(chatId, uploaded.error);
      return;
    }
    if (mediaGroupId) {
      cache.put("mg_" + mediaGroupId, JSON.stringify({
        folderId: dest.folderId,
        destLabel: dest.label,
        student: action.student || senderStudent,
        destType: action.destination
      }), 300);
    }
  }

  if (action.intent === "log_individual_requirement") {
    const operator = action.student || senderStudent;
    const reqUpdated = incrementStudentRequirement(
      operator,
      action.subject || "Restorative",
      action.procedure || "",
      todayStr,
      action.supervisor || "",
      action.signature_status || "Pending",
      uploaded ? uploaded.url : ""
    );
    appendSystemIndex(newRecordId("REQ"), messageId, operator, "individual_requirement", dest ? dest.folderId : "", uploaded ? uploaded.id : "", "Success", (action.subject || "") + " - " + (action.procedure || ""));
    sendMsg(
      chatId,
      "Individual requirement updated:\n• Student: " + operator +
      "\n• Subject: " + (action.subject || "Restorative") +
      "\n• Matched row: " + reqUpdated +
      "\n• Signature: " + (action.signature_status || "Pending") +
      (uploaded ? "\n• File: " + uploaded.url : "")
    );
    return;
  }

  if (action.intent === "log_ccc_procedure" || action.intent === "upload_ccc_media") {
    const subject = action.subject || "General";
    const tooth = action.tooth_area || "Unspecified";
    const proc = action.procedure || "Clinical Session";
    const operator = action.student || senderStudent;
    const stage = action.treatment_stage || "Ongoing";
    const sig = action.signature_status || "Pending";

    let sessionUrl = dest ? dest.sessionUrl : "";
    let folderId = dest ? dest.folderId : "";
    let label = dest ? dest.label : "";
    if (!sessionUrl) {
      const sess = getOrCreateTreatmentSession(todayStr, subject, tooth, proc);
      sessionUrl = sess.sessionUrl;
      folderId = sess.sessionId;
      label = "01 — CCC / Treatment Sessions / " + sess.sessionName;
    }

    try {
      if (action.intent === "log_ccc_procedure" || (action.procedure && action.tooth_area)) {
        const ss = SpreadsheetApp.openById(REGISTRY.cccTrackerId);
        ss.getSheetByName("Treatment Log").appendRow([
          recId, todayStr, operator, subject, tooth, proc, stage, action.supervisor || "", sig, action.notes || "", sessionUrl
        ]);
        if (stage === "Completed") {
          syncTreatmentPlanCompletion(ss, tooth, proc, todayStr);
        }
      }
      appendSystemIndex(recId, messageId, operator, action.destination || "ccc_treatment_session", folderId, uploaded ? uploaded.id : "", "Success", action.notes || proc);
    } catch (err) {
      sendMsg(
        chatId,
        "Partial operation warning:\n• Drive folder: " + label +
        (uploaded ? "\n• Uploaded file: " + uploaded.url : "") +
        "\n• Sheets update FAILED: " + err.message
      );
      return;
    }

    if (action.subject && action.tooth_area) {
      cache.put("recent_" + chatId, todayStr + " | " + operator + " | " + subject + " | " + tooth + " | " + proc, 7200);
    }

    let reply = "Recorded successfully:\nCCC -> " + subject + " -> " + tooth + "\nOperator: " + operator + "\nProcedure: " + proc + " (" + stage + ")\nSupervisor signature: " + sig + "\nFolder: " + label;
    if (uploaded) reply += "\nFile: " + uploaded.url;
    if (fileInfo && fileInfo.isCompressedPhoto) reply += "\n\nTip: Send clinical photos as File in Telegram to preserve full RAW/DNG quality.";
    sendMsg(chatId, reply);
    return;
  }

  if (uploaded) {
    appendSystemIndex(recId, messageId, action.student || senderStudent, action.destination || "extras", dest.folderId, uploaded.id, "Success", action.academic_title || fileInfo.filename);
    sendMsg(chatId, "Uploaded successfully:\n• Student: " + (action.student || senderStudent) + "\n• Folder: " + dest.label + "\n• File: " + uploaded.url);
    return;
  }

  sendMsg(chatId, "Nothing to record. Could you clarify what you'd like me to log or upload?");
}

function getOrCreateTreatmentSession(dateStr, subject, tooth, proc) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const root = DriveApp.getFolderById(REGISTRY.destinations.ccc_sessions);
    const name = dateStr + " — " + subject + " — " + tooth + " — " + proc;
    const iter = root.getFoldersByName(name);
    const sessionFolder = iter.hasNext() ? iter.next() : root.createFolder(name);

    const pIter = sessionFolder.getFoldersByName("Photos");
    const photosFolder = pIter.hasNext() ? pIter.next() : sessionFolder.createFolder("Photos");

    const rIter = sessionFolder.getFoldersByName("Radiographs");
    const radFolder = rIter.hasNext() ? rIter.next() : sessionFolder.createFolder("Radiographs");

    return {
      sessionId: sessionFolder.getId(),
      sessionName: name,
      sessionUrl: sessionFolder.getUrl(),
      photosId: photosFolder.getId(),
      radiographsId: radFolder.getId()
    };
  } finally {
    lock.releaseLock();
  }
}

function resolveDestinationFolder(action, dateStr) {
  const d = REGISTRY.destinations;
  if (action.destination === "ccc_preop") return { folderId: d.ccc_preop, label: "01 — CCC / 00 — Pre-operative", sessionUrl: "https://drive.google.com/drive/folders/" + d.ccc_preop };
  if (action.destination === "ccc_cbct") return { folderId: d.ccc_cbct, label: "01 — CCC / 02 — CBCT", sessionUrl: "https://drive.google.com/drive/folders/" + d.ccc_cbct };
  if (action.destination === "ccc_treatment_session") {
    const sess = getOrCreateTreatmentSession(dateStr, action.subject || "General", action.tooth_area || "General", action.procedure || "Clinical Session");
    if (action.media_role === "radiograph") return { folderId: sess.radiographsId, label: "01 — CCC / Treatment Sessions / " + sess.sessionName + " / Radiographs", sessionUrl: sess.sessionUrl };
    return { folderId: sess.photosId, label: "01 — CCC / Treatment Sessions / " + sess.sessionName + " / Photos", sessionUrl: sess.sessionUrl };
  }
  if (action.destination && action.destination.indexOf("portfolio_") === 0) {
    const sub = action.destination.replace("portfolio_", "");
    const p = action.student === "Hussein" ? d.hussein_portfolio : d.karim_portfolio;
    return { folderId: p[sub], label: (action.student || "Karim") + " / Academic Portfolio / " + sub, sessionUrl: "" };
  }
  if (action.destination && action.destination.indexOf("extras_") === 0) {
    const sub = action.destination.replace("extras_", "");
    return { folderId: d.extras[sub], label: "04 — EXTRAS / " + sub, sessionUrl: "" };
  }
  return { folderId: d.extras.to_be_sorted, label: "04 — EXTRAS / 00 — To Be Sorted", sessionUrl: "" };
}

function incrementStudentRequirement(student, subject, proc, dateStr, supervisor, sigStatus, evidenceUrl) {
  const trackerId = student === "Hussein" ? REGISTRY.husseinTrackerId : REGISTRY.karimTrackerId;
  const sh = SpreadsheetApp.openById(trackerId).getSheetByName("Requirements");
  const lastRow = sh.getLastRow();
  if (lastRow < 8) return "No requirement rows found";
  const rows = sh.getRange(8, 1, lastRow - 7, 10).getValues();
  let matchIdx = -1;
  const procLower = (proc || "").toLowerCase();
  for (let i = 0; i < rows.length; i++) {
    const rSubj = String(rows[i][0] || "").toLowerCase();
    const rReq = String(rows[i][1] || "").toLowerCase();
    if (rSubj === subject.toLowerCase() && procLower && rReq.indexOf(procLower) !== -1) {
      matchIdx = i;
      break;
    }
  }
  if (matchIdx === -1) {
    for (let i = 0; i < rows.length; i++) {
      if (String(rows[i][0] || "").toLowerCase() === subject.toLowerCase()) {
        matchIdx = i;
        break;
      }
    }
  }
  if (matchIdx === -1) return "No matching subject row";
  const rowNum = matchIdx + 8;
  const curDone = Number(rows[matchIdx][3] || 0);
  sh.getRange(rowNum, 4).setValue(curDone + 1);
  sh.getRange(rowNum, 6).setValue(dateStr);
  if (supervisor) sh.getRange(rowNum, 7).setValue(supervisor);
  sh.getRange(rowNum, 8).setValue(sigStatus);
  if (evidenceUrl) sh.getRange(rowNum, 9).setValue(evidenceUrl);
  return String(rows[matchIdx][1]);
}

function syncTreatmentPlanCompletion(ss, tooth, proc, dateStr) {
  const sh = ss.getSheetByName("Treatment Plan");
  if (!sh || sh.getLastRow() < 4) return;
  const rows = sh.getRange(4, 1, sh.getLastRow() - 3, 8).getValues();
  for (let i = 0; i < rows.length; i++) {
    const rTooth = String(rows[i][0] || "").toLowerCase();
    const rProc = String(rows[i][2] || "").toLowerCase();
    if (tooth && rTooth.indexOf(tooth.toLowerCase()) !== -1 && (!proc || rProc.indexOf(proc.toLowerCase()) !== -1)) {
      sh.getRange(i + 4, 5).setValue("Completed");
      sh.getRange(i + 4, 7).setValue(dateStr);
      break;
    }
  }
}

function appendSystemIndex(recId, messageId, student, destType, folderId, fileId, status, notes) {
  const ss = SpreadsheetApp.openById(REGISTRY.cccTrackerId);
  ss.getSheetByName("_System_Index").appendRow([
    recId, new Date().toISOString(), "Telegram", String(messageId), student, destType, folderId, fileId, status, notes
  ]);
}

function newRecordId(prefix) {
  const d = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyyMMdd");
  const r = Math.random().toString(36).substring(2, 8).toUpperCase();
  return prefix + "-" + d + "-" + r;
}

function updateSignatureInLog(tooth, proc, supervisor) {
  const sh = SpreadsheetApp.openById(REGISTRY.cccTrackerId).getSheetByName("Treatment Log");
  const lastRow = sh.getLastRow();
  if (lastRow < 4) return false;
  const rows = sh.getRange(4, 1, lastRow - 3, 11).getValues();
  let targetRow = null;
  for (let i = rows.length - 1; i >= 0; i--) {
    const rTooth = String(rows[i][4] || "").toLowerCase();
    const rProc = String(rows[i][5] || "").toLowerCase();
    if ((tooth && rTooth.indexOf(tooth.toLowerCase()) !== -1) || (proc && rProc.indexOf(proc.toLowerCase()) !== -1)) {
      targetRow = i + 4;
      break;
    }
  }
  if (!targetRow) targetRow = lastRow;
  sh.getRange(targetRow, 9).setValue("Signed");
  if (supervisor) sh.getRange(targetRow, 8).setValue(supervisor);
  return true;
}

function readRecordsContext() {
  const logSh = SpreadsheetApp.openById(REGISTRY.cccTrackerId).getSheetByName("Treatment Log");
  const evSh = SpreadsheetApp.openById(REGISTRY.dashboardId).getSheetByName("Academic Events");
  return {
    ccc_treatment_log: logSh.getLastRow() >= 4 ? logSh.getRange(3, 1, logSh.getLastRow() - 2, 11).getValues() : [],
    academic_events: evSh.getLastRow() >= 4 ? evSh.getRange(3, 1, evSh.getLastRow() - 2, 8).getValues() : []
  };
}

function getLiveSummary() {
  const vals = SpreadsheetApp.openById(REGISTRY.cccTrackerId).getSheetByName("Case Overview").getRange("A10:B18").getDisplayValues();
  return "CCC & Fifth Year Live Summary:\n" + vals.map(r => "• " + r[0] + ": " + r[1]).join("\n");
}

function getUnsignedProcedures() {
  const sh = SpreadsheetApp.openById(REGISTRY.cccTrackerId).getSheetByName("Treatment Log");
  if (sh.getLastRow() < 4) return "No procedures logged yet.";
  const rows = sh.getRange(4, 1, sh.getLastRow() - 3, 11).getDisplayValues();
  const pending = rows.filter(r => String(r[8]).toLowerCase() === "pending");
  if (!pending.length) return "All logged CCC procedures are signed!";
  return "Unsigned CCC Procedures (" + pending.length + "):\n" + pending.slice(-10).map(r => "• " + r[1] + " | " + r[2] + " | " + r[3] + " — " + r[4] + " (" + r[5] + ")").join("\n");
}

function getUpcomingEvents() {
  const sh = SpreadsheetApp.openById(REGISTRY.dashboardId).getSheetByName("Academic Events");
  if (sh.getLastRow() < 4) return "No upcoming academic events logged yet.";
  const rows = sh.getRange(4, 1, sh.getLastRow() - 3, 8).getDisplayValues();
  const up = rows.filter(r => String(r[6]).toLowerCase() === "upcoming");
  if (!up.length) return "No upcoming academic events.";
  return "Upcoming Academic Events (" + up.length + "):\n" + up.slice(0, 10).map(r => "• " + r[1] + " | " + r[3] + " | " + r[2] + ": " + r[4]).join("\n");
}

function callGeminiWithRetry(payload) {
  const key = getProp("GEMINI_API_KEY");
  const url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=" + key;
  let lastErr = "Unknown error";
  for (let attempt = 0; attempt < 3; attempt++) {
    const res = UrlFetchApp.fetch(url, {
      method: "post",
      contentType: "application/json",
      payload: JSON.stringify(payload),
      muteHttpExceptions: true
    });
    const code = res.getResponseCode();
    if (code >= 200 && code < 300) {
      return JSON.parse(res.getContentText());
    }
    lastErr = "HTTP " + code + ": " + res.getContentText().slice(0, 150);
    if ((code === 429 || code >= 500) && attempt < 2) {
      Utilities.sleep(1200 * Math.pow(2, attempt));
      continue;
    }
    throw new Error(lastErr);
  }
  throw new Error(lastErr);
}

function classifyWithGemini(text, senderStudent, hasMedia, filename, priorCtx) {
  const today = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyy-MM-dd");
  const sysPrompt =
    "You are the clinical & academic documentation AI for Fifth Year Dental School (Karim and Hussein).\n" +
    "Today: " + today + ". Authorized sender: " + senderStudent + ".\n" +
    "Map shorthand: RCT/WL/obturation->Endodontics, composite/GIC->Restorative, crown/PFM/FPD->Fixed Prosthodontics, RPD/CD->Removable Prosthodontics, SRP/flap->Periodontology, XLA/extraction->Maxillofacial.\n" +
    "Use intent='log_individual_requirement' ONLY when the user explicitly says it is their own individual requirement (not CCC). Otherwise shared clinical work goes to 'log_ccc_procedure' or 'upload_ccc_media'.\n" +
    "ZERO-GUESS POLICY: Never guess student if 'we did' without name (clarify ['Karim','Hussein']); never guess tooth if ambiguous (e.g. upper premolar -> clarify ['Upper 4','Upper 5']); never invent Signed unless stated.\n" +
    "Return JSON with fields: intent (log_ccc_procedure|upload_ccc_media|log_individual_requirement|upload_academic_doc|log_academic_event|update_signature|query_records|clarify|greeting_or_help), student, subject, date, tooth_area, procedure, treatment_stage, signature_status, supervisor, notes, destination (ccc_treatment_session|ccc_preop|ccc_cbct|portfolio_quizzes_exams|portfolio_marks_grades|portfolio_presentations|portfolio_certificates_other|extras_quizzes_announcements|extras_schedules_dates|extras_general_info|extras_to_be_sorted), media_role (photo|radiograph|cbct|document), academic_event_type, academic_title, query_question, clarification_question, clarification_options (array).";

  const userPrompt = "Message: " + (text || "(no caption)") + "\nHas media: " + hasMedia + (filename ? "\nFilename: " + filename : "") + (priorCtx ? "\nContext: " + priorCtx : "");
  const data = callGeminiWithRetry({
    system_instruction: { parts: [{ text: sysPrompt }] },
    contents: [{ parts: [{ text: userPrompt }] }],
    generationConfig: { responseMimeType: "application/json", temperature: 0.1 }
  });
  let raw = data.candidates[0].content.parts[0].text.trim();
  raw = raw.replace(/^```json\s*/i, "").replace(/```$/i, "").trim();
  return JSON.parse(raw);
}

function answerQueryWithGemini(question, ctx) {
  const data = callGeminiWithRetry({
    contents: [{ parts: [{ text: "Answer concisely using ONLY this data:\nQuestion: " + question + "\nData: " + JSON.stringify(ctx) }] }],
    generationConfig: { temperature: 0.1 }
  });
  return data.candidates[0].content.parts[0].text;
}
