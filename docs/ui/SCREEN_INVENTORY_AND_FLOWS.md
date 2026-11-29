# RideConnect — Complete Screen Inventory, User Flows & Wireframes

> **Core Product Clarity**: Every discovery, posting, and detail screen explicitly separates **Model A (`EXISTING_CAB`)** and **Model B (`PERSONAL_VEHICLE`)** and uses sharing terminology (*"Post Already-Booked Cab"*, *"Request to Join"*, *"Suggested Contribution"*)—never *"Book Cab"* or *"Hire Driver"*.

---

## 1. Complete Screen Inventory (Groups A–J)

| Group | Screens Included |
|---|---|
| **A. Auth & Onboarding (10)** | Splash, Welcome (Model A/B explainer), Sign-Up (`@stu.upes.ac.in`), Login, Email/Mobile OTP Verify, Student ID Upload, Profile Setup (Bidholi/Kandoli, Gender), Verification Pending, Verification Successful, Forgot & Reset Password |
| **B. Main Dashboard (7)** | Student Home Dashboard, Upcoming Rides, Recommended Rides (with match explanation), Recent Activity, Quick Actions (`Find Ride`, `Post Cab`, `Post Carpool`, `SOS`), Safety Info Card, Notifications Preview |
| **C. Ride Discovery (10)** | Search Rides, From/To Location Picker (UPES/Dehradun anchors), Date/Time Picker, Available Ride Listing, Map + List Toggle (OSM/Leaflet), Filters (`EXISTING_CAB`/`PERSONAL_VEHICLE`, `female_only`, `max_contribution`), Sort (`match_score`, `departure_at`, `contribution`), Ride Details, Match Score Explanation Drawer, No Matching Rides Empty State |
| **D. Post a Ride (2 Distinct Flows)** | **Flow A (`EXISTING_CAB`)**: Pickup, Destination, Date/Time, External Cab Provider (`Uber`/`Ola`/`Rapido`), Optional Private Booking Ref (masked), Available Seats, Suggested Contribution, Preferences, Explicit *"Already Booked — RideConnect Does Not Book Cabs"* Confirmation, Publish.<br>**Flow B (`PERSONAL_VEHICLE`)**: Verified Vehicle Picker, Vehicle Verification Badge, Pickup/Destination, Date/Time, Available Seats, Estimated Expense Contribution, Max Detour, Preferences, Publish. |
| **E. Join Request Management (9)** | Request to Join Sheet, Request Confirmation, My Pending Requests, Owner Incoming Requests Queue, Approve/Reject Controls, Live Seat Availability Update, Accepted Request (with `RC-XXXX` participation code), Rejected Request, Withdrawal/Cancellation Modal |
| **F. Ride Management (9)** | Ride Details Dashboard, Confirmed Passenger List (phone numbers hidden), Ride Owner Control Panel, Contribution Agreement & Cash/Sandbox UPI Ledger, Start Ride Confirmation, In-Progress Ride View, End Ride Confirmation, Completed Ride Summary, Cancellation & No-Show Reporting |
| **G. Communication (5)** | 1:1 Coordination Chat, Confirmed Ride Group Chat, Message Requests, Notifications Inbox, Report & Block User Sheet |
| **H. Safety Centre (8)** | Safety Dashboard, Trusted Contacts Manager, Consent-Based Live Location Sharing (explicit toggle + auto-stop notice), **SOS Emergency Screen (zero AI dependency)**, Emergency Confirmation & Dispatch Status, Safety Incident Report Form, Share Trip Details Link, Privacy & Location Permissions |
| **I. Profile & Settings (12)** | Student Profile, Edit Profile, Verification Status, Vehicle Management (RC/DL), Ride History, Reviews & Ratings, Explainable Trust Breakdown, Privacy Settings, Notification Preferences, Account Security (Sessions/Login History), Help & Support Tickets, Logout & Account Deletion |
| **J. Admin Dashboard (9)** | Admin Overview, Student Verification Queue (signed URL ID viewer), Ride Moderation, Reports & Complaints, Safety Incidents & Active SOS Monitor, User Management (Suspend/Restore), Immutable Audit Logs, Platform Analytics, Appeals & Moderation History |

---

## 2. Core User Journey Diagrams (Flows 1–5)

```mermaid
flowchart LR
    subgraph Flow1["Flow 1: Student Discovery & Join"]
        S1["Register (@stu.upes.ac.in)"] --> S2["Verify OTP & Student ID"]
        S2 --> S3["Search Rides (Bidholi -> ISBT)"]
        S3 --> S4["View Ride Details & Match Explanation"]
        S4 --> S5["Send Join Request"]
        S5 --> S6["Owner Approves -> Confirmed Participant"]
    end
```

```mermaid
flowchart LR
    subgraph Flow2_3["Flows 2 & 3: Posting Model A (Cab) & Model B (Personal Vehicle)"]
        P1["Select Ride Type"] --> P2["EXISTING_CAB: Provider + Private Ref"]
        P1 --> P3["PERSONAL_VEHICLE: Verified 2W/4W"]
        P2 & P3 --> P4["Set Seats & Transparent Contribution"]
        P4 --> P5["Publish -> Review Join Requests -> Approve & Coordinate"]
    end
```

```mermaid
flowchart LR
    subgraph Flow4_5["Flows 4 & 5: Independent SOS & Ride Cancellation"]
        E1["Tap SOS (No AI Dependency)"] --> E2["Confirm -> Notify Trusted Contacts + Admin Desk"]
        C1["Owner Cancels Ride"] --> C2["Notify Confirmed Participants + Expire GPS + Update Contributions"]
    end
```

---

## 3. Key Screen Wireframes (Implementation-Ready)

### 3.1 Ride Discovery (Mobile List + Desktop Split)
```text
+-------------------------------------------------------------------+
| [RideConnect]   Search: UPES Bidholi  ->  ISBT Dehradun  [Filter] |
+-------------------------------------------------------------------+
| [All] [Existing Cab] [Personal Vehicle] [Female-Only] [<= Rs.300] |
+-------------------------------------------------------------------+
|  +-------------------------------------------------------------+  |
|  | [EXISTING CAB: UBER]  [Verified Student]   Match: 92% [?]   |  |
|  | UPES Bidholi Gate  --->  ISBT Dehradun                      |  |
|  | Today, 05:30 PM  |  2 seats left  |  Rs. 225 / seat         |  |
|  | Why matched: Pickup 120m • Dest 180m • Departs in window    |  |
|  |                                     [View & Request Seat]   |  |
|  +-------------------------------------------------------------+  |
|  +-------------------------------------------------------------+  |
|  | [PERSONAL VEHICLE: Swift] [Female-Only] [Verified]          |  |
|  | UPES Kandoli  --->  Clock Tower                             |  |
|  | Today, 06:00 PM  |  1 seat left   |  Rs. 100 / seat         |  |
|  |                                     [View & Request Seat]   |  |
|  +-------------------------------------------------------------+  |
+-------------------------------------------------------------------+
| [Home]        [Search]        [+ Post]        [Chats]       [SOS] |
+-------------------------------------------------------------------+
```

### 3.2 Safety Centre & Independent SOS Screen
```text
+---------------------------------------------------+
| <- Safety Centre                                  |
+---------------------------------------------------+
| [!] EMERGENCY SOS (Works independently of AI)     |
|     [   HOLD 2s TO TRIGGER SOS ALERT   ]          |
|     Notifies your Trusted Contacts & Admin Desk.  |
+---------------------------------------------------+
| Live Location Sharing: [ OFF / ON (Consent) ]     |
| * Only visible to confirmed ride participants.    |
| * Automatically stops when ride ends/cancels.     |
+---------------------------------------------------+
| Trusted Contacts (2 active)           [+ Add]     |
| - Mom (+91 ****3210)                              |
| - Hostel Warden (+91 ****8811)                    |
+---------------------------------------------------+
```

---

## 4. UI Implementation Roadmap

1. **UI Phase A (Foundation)**: Implement `tokens.css` (Light/Dark), `i18n` (EN/HI/Hinglish), responsive `AppShell` (Sidebar + Mobile Bottom Nav), and Auth/Verification screens wired to `/api/v1/auth` & `/verification`.
2. **UI Phase B (Core Ride Sharing)**: Ride Discovery (OSM/Leaflet map + list + match explanation), `EXISTING_CAB` & `PERSONAL_VEHICLE` Post Wizards, Join Request Manager, and Contribution Agreement UI.
3. **UI Phase C (Real-Time, Safety & Admin)**: WebSocket Chat, Consent-Scoped GPS toggle, Independent SOS screen, and Admin Verification/Moderation Dashboard.
