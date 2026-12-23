# RMKCET Event Hub: design

**Why:** students find, register for and track college events with a verified college email; staff run events within their permissions.

**First goal:** a department admin publishes an event, a student registers, a coordinator records attendance.

**Failure even if it runs:** one person seeing another's data, overbooked events, sample data passed off as real.

## Constraints
- Zoho Catalyst only, project `1Events`, India data center. Circuits is unavailable there.
- Development environment only until the owner approves Production (billed). Development allows 25 app users.
- Only verified addresses at exactly `rmkcet.ac.in` get student access.
- UTC in storage, `Asia/Kolkata` on screen.
- Real email needs a sender the college approves. In-app notifications come first.

## Approaches
1. **Slate frontend and FastAPI on AppSail (chosen; stack set by the owner).** Two domains, so calls carry a Catalyst token and need CORS.
2. AppSail serving both: one domain, but the site suffers API cold starts.
3. Functions only: fits Catalyst, but does not suit a FastAPI application.

## Decisions (builder's calls)
- **SDK isolation.** `zcatalyst-sdk` 1.6.0 stores credentials on the thread and never clears them. Every SDK call goes through `CatalystGateway`, which gives it an empty store and restores the thread after.
- **Forged platform headers.** Requests that repeat an `X-ZC-*` header are rejected.
- **Last seat.** No transactions were found. A registration is one row with two unique columns: `seat_key` (`event:seat number`) and `active_key` (`event:student`). A clash on the first tries the next seat; on the second it is a duplicate. Cancelling rewrites both keys.
- **Table access.** App User gets no direct table permissions. Data is reached only through the API.
- **Roles** live in `RoleAssignments`, never in client input.
- **Optional services** are never needed to register.

## Left to the builder
Component structure, visual detail within the brief, and cache lifetimes.
