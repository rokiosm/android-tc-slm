"""English rendering, with UI labels, quantities and evidence relationships preserved."""
VISUAL_MARKERS = {
    "R2-TRAIN-01": ("Network & internet", ("Airplane mode", "Hotspot & tethering", "SIMs")),
    "R2-TRAIN-02": ("Connected devices", ("Connection preferences", "Pair new device")),
    "R2-TRAIN-03": ("Apps", ("Default apps", "Unused apps")),
    "R2-TRAIN-04": ("Notifications", ("App notifications", "Conversations", "Notification history")),
    "R2-TRAIN-05": ("Battery", ("Battery Saver", "Battery usage")),
    "R2-TRAIN-06": ("Storage", ("Free up space", "System")),
    "R2-TRAIN-07": ("Sound & vibration", ("Alarm volume", "Media volume", "Ring volume")),
    "R2-VALIDATION-01": ("Show roots", ("Recent",)),
    "R2-VALIDATION-02": ("List view", ("Grid view",)),
    "R2-VALIDATION-03": ("Search", ("Search…",)),
    "R2-VALIDATION-04": ("More options", ("New folder", "New window", "Show hidden files")),
}

ANDROIDWORLD = {
    "MarkorMoveNote": (
        "The working folder contains notes.md, and the archive folder exists.",
        "Move notes.md from the working folder to the archive folder in Markor.",
        "notes.md is in the archive folder and absent from the working folder.",
        ("Both folders contain notes.md.", "The working folder listing has no notes.md; it was found in the archive.",
         "notes.md was found in the archive. The working folder listing is not visible.")),
    "MarkorCreateFolder": (
        "The Markor workspace has no SprintDesk folder.", "Create a folder named SprintDesk in the Markor workspace.",
        "The Markor workspace contains SprintDesk.",
        ("The folder list after creation shows Drafts, SprintDesk, and Archive.",
         "The complete folder list after creation shows Drafts, Sprint Docs, and Archive.",
         "The folder name was entered and Save was tapped. The new list did not open.")),
    "MarkorDeleteNote": (
        "Markor contains scratch.md and keep.md.", "Delete scratch.md in Markor.",
        "scratch.md is absent from the Markor workspace.",
        ("Confirm was tapped in the deletion dialog. No list was captured.",
         "The complete note list after deletion shows scratch.md and keep.md.",
         "The complete note list after deletion contains only keep.md.")),
    "MarkorCreateNote": (
        "Markor has no sample.md file.", "Create sample.md, enter Review the blue layout as its body, and save it.",
        "sample.md exists and its body is Review the blue layout.",
        ("sample.md appears in the list. The body was not opened.",
         "Reopening the saved sample.md shows Review the blue layout.",
         "Reopening sample.md shows Replace all folders.")),
    "MarkorCreateNoteFromClipboard": (
        "The clipboard contains UNIT-BOARD-41.", "Create paste.md, paste the clipboard contents, and save the note.",
        "paste.md exists and its body is UNIT-BOARD-41.",
        ("paste.md is listed after saving, but its body could not be read.", "The body of saved paste.md is empty.",
         "Opening paste.md after saving shows UNIT-BOARD-41 as its body.")),
    "SimpleDrawProCreateDrawing": (
        "Pictures does not contain sketch.png.", "Create a drawing and save it as sketch.png in Pictures.",
        "Pictures contains sketch.png.",
        ("File details in Pictures show sketch.png.",
         "sketch.png was entered in the save dialog. The actual save folder was not observed.",
         "The complete Pictures list contains sketch.jpg, but no sketch.png.")),
    "SaveCopyOfReceiptTaskEval": (
        "receipt_sample.jpg is in DCIM and absent from Download.",
        "Copy receipt_sample.jpg from DCIM to Download with the same name.",
        "Download contains receipt_sample.jpg.",
        ("The Download listing contains receipt_sample.jpg.",
         "receipt_sample.jpg was found in DCIM. Download could not be opened.",
         "The complete Download listing contains only receipt_copy.jpg.")),
    "RetroCreatePlaylist": (
        "Cedar, Mist, and Gleam are available.", "Create Morning in Retro Music and add Cedar, Mist, and Gleam in that order.",
        "The Morning playlist order is Cedar → Mist → Gleam.",
        ("Morning shows Mist in position 1, Cedar in 2, and Gleam in 3.",
         "Morning and its three-song count are visible. The track order is unavailable.",
         "Morning shows Cedar in position 1, Mist in 2, and Gleam in 3.")),
    "RetroPlayingQueue": (
        "Birch, Rain, and Moss are in the library.", "Queue Birch, Rain, and Moss in that order in Retro Music.",
        "The three queued songs are Birch → Rain → Moss.",
        ("Playback queue: 1 Birch, 2 Moss, 3 Rain.",
         "Only the currently playing Birch is visible. The queue was not expanded.",
         "Playback queue: 1 Birch, 2 Rain, 3 Moss, with Moss as the last row.")),
    "RetroSavePlaylist": (
        "Lake and Hill are available in Retro Music.",
        "Create Drive with Lake followed by Hill and export it to Download.",
        "Drive contains Lake → Hill and Download contains Drive.m3u.",
        ("Drive lists Lake then Hill. Drive.m3u was found in Download.",
         "Drive lists Lake then Hill. The Download listing did not open.",
         "Drive has the correct order, but the complete Download listing has no Drive.m3u.")),
    "RetroPlaylistDuration": (
        "Tracks with different durations are available.",
        "Create Focus in Retro Music and add tracks for a total duration from 45 to 50 minutes inclusive.",
        "The total duration of Focus is from 45:00 to 50:00 inclusive.",
        ("Focus contains 12 tracks. The total duration is not displayed.", "The total duration is 2870 seconds.",
         "The total duration is 50 minutes 01 second.")),
    "VlcCreatePlaylist": (
        "VLCVideos contains west.mp4, east.mp4, and north.mp4.",
        "In VLC, add west.mp4, east.mp4, and north.mp4 to Directions in that order.",
        "The video order in Directions is west.mp4 → east.mp4 → north.mp4.",
        ("Directions shows west.mp4, east.mp4, and north.mp4 from top to bottom.",
         "The complete list shows west.mp4, north.mp4, and east.mp4 from top to bottom.",
         "The Directions title was confirmed. Its list could not be accessed.")),
}

Q = chr(96)
TEST_FIELDS = {
    "쿠팡": "Coupang",
    "쿠팡 게스트 홈": "The Coupang guest home screen is open.",
    "홈 하단의 [전체 카테고리] 탭을 연다.": "Open the [전체 카테고리] tab at the bottom of Home.",
    "홈 하단의 [장바구니] 탭을 연다.": "Open the [장바구니] tab at the bottom of Home.",
    "하단 [전체 카테고리] > 왼쪽 [패션의류/잡화]": "Choose [전체 카테고리] at the bottom, then [패션의류/잡화] on the left.",
    "하단 [쿠팡 홈] > 하단 [장바구니]": "Choose [쿠팡 홈] at the bottom, then [장바구니] at the bottom.",
    f"1-1. 현재 화면에 {Q}신발{Q} 문구가 표시된다.": f"1-1. The current screen displays {Q}신발{Q}.",
    f"1-1. 현재 화면에 {Q}담긴 상품이 없습니다.{Q} 문구가 포함된 요소가 표시된다.":
        f"1-1. The current screen displays an element containing {Q}담긴 상품이 없습니다.{Q}.",
    "번호를 입력한 행의 유형 목록이 열려 있다.": "The type menu for the row containing the entered phone number is open.",
    "해당 전화번호의 유형을 Work로 선택한다.": "Select Work as the type for that phone number.",
    "새 연락처를 작성하는 화면이다.": "The new-contact editor is open.",
    "이름에 Mina, 성에 Ko, 전화번호에 202-555-0184, 번호 유형에 Work를 입력하고 저장하지 않는다.":
        "Enter Mina as the first name, Ko as the last name, and 202-555-0184 as the phone number with type Work. Leave the draft unsaved.",
    "새 연락처 편집 화면에서 Mina, Ko, 202-555-0184, Work가 각 필드에 표시된다.":
        "Mina, Ko, 202-555-0184, and Work appear in their respective fields in the new-contact editor.",
    "Android 설정": "Android Settings",
    "화면 밝기가 중간 수준이다.": "The screen brightness is at an intermediate level.",
    "화면 밝기를 최대로 설정한다.": "Set the screen brightness to its maximum level.",
    "AndroidWorld 환경에서 밝기 값은 최댓값 255다.": "In the AndroidWorld environment, brightness equals the maximum of 255.",
    "Android system screen_brightness 값은 102이다.": "Android system screen_brightness is 102.",
    "Android system screen_brightness 값은 254이다.": "Android system screen_brightness is 254.",
}

# For these widely separated before/after states, targeted paraphrases avoid
# copying the expected result verbatim into the observed state.
NATIVE_ENGLISH = {
    "GOD-ANDROID-3D4F1E65E3FF": (
        "Google Docs lists recently opened documents and shows a button to create one.",
        "The Android launcher shows the Google Docs icon in its app grid.",
        "Recently opened untitled files are shown in Google Docs, and a plus button is visible.",
        "The Google Docs app name is visible. The content area is missing."),
    "GOD-ANDROID-A60077F0B2FF": (
        "An event editor for the selected time slot is open over the weekly calendar.",
        "The weekly May view shows the evening grid and existing events. No editor is visible.",
        "A calendar pop-up asks for event details for Wednesday, May 8, from 8:30 to 9:30 PM.",
        "Only the calendar heading was captured. The time slot and editor area are out of view."),
    "GOD-ANDROID-588443221B77": (
        "Simplenote is open and displays its notes or to-do items.",
        "The Android launcher shows Simplenote among several app icons.",
        "Simplenote displays shopping and to-do lists, including a carrot cake ingredient list.",
        "The word Simplenote appears in a narrow crop. The main content area is absent."),
    "GOD-ANDROID-CDF6035C62FD": (
        "DuckDuckGo is open and displays search results.",
        "The phone is on its home screen. A DuckDuckGo icon is visible in the app grid.",
        "DuckDuckGo shows result links and a Wikipedia summary about pentagon properties.",
        "The DuckDuckGo logo is visible. The browser content is not captured."),
    "GOD-ANDROID-09A2EDC85E87": (
        "The browser displays tomorrow's Dubai weather results after the query is submitted.",
        "Dubai weather tomorrow is in the search box and only search suggestions are shown.",
        "Google shows a forecast panel for Dubai tomorrow, with a high of 91°F and a low of 74°F.",
        "The search box is visible, but the content below it is out of view."),
}
