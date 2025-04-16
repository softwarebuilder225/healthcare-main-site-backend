# OAuth Authentication Workflow Analysis

## Scenario 1: New User Using Google OAuth Only

**Step 1: User Initiates Google Login**
- User clicks "Login with Google" button
- The fronted calls the backend API - `GET /auth/oauth/{provider}`. The backend code handler_auth_oauth_init.py:
  - Generates random state token
  - Stores state token with redirect URI in database
  - Returns Google authorization URL (Something like this - https://accounts.google.com/o/oauth2/v2/auth?client_id=YOUR_CLIENT_ID&redirect_uri=https://your-app.com/callback&response_type=code&scope=openid profile email&state=random32characterstoken&access_type=offline&prompt=consent)
- Frontend redirects the user to this URL

**Step 2: User Authenticates with Google**
- Google Authorization URL redirects the user to Google consent screen
- User approves access to their Google account
- The authorization URL also had a redirect URI. Google redirects the user back to our app (redirect URI) and also sends the authorization code and state parameters.

**Step 3: Handle OAuth Callback**
- Frontend then calls  the backend API - `GET /auth/oauth/{provider}/callback?code=<code>&state=<state>`
- Example = `https://your-frontend-domain.com/oauth/callback?provider=google&code=4/0AeaYSHCgTyl-JmM8x84CqUwmL2_BGYnXkYjZR9...&state=randomStateTokenGenerated`
- Backend executes `handler_auth_oauth_callback.py`:
  - Verifies state token for CSRF protection
  - Exchanges code for Google access token
  - Retrieves user info from Google API
  - Checks if account exists with this provider ID in the accounts table
   - If user found in accounts table, get the users.id or accounts.user_id and proceed with session token and JWT access token creation
   - If user not found in accounts table, check if user with email exists in User Table ( check using email )
      - If the user doesnt also exist in the user table
         - Creates new user in users table with Google profile info
         - Create an oauth account in accounts table
         - Links OAuth account to the new user
         - Proceed to create the session and JWT access token
  - Creates session and JWT access token
   - JWT access tokens are signed by Kitsa using private keys stored in secrets manager for the specific user.id
   - Frontend uses session token to check whether a user's session is valid or not.
   - JWT access tokens are used to authenticate the user to use Kitsa APIs
  - Returns JWT access token, session token and user info to frontend.

**Result:** New user account created and logged in, linked to Google account.

## Scenario 2: Existing Email User Logs in with Google

**Steps 1-2:** Same as Scenario 1

**Step 3: Handle OAuth Callback**
- Same as above until email check
- Backend finds existing user with same email
- Links Google account to existing user
- Creates session and JWT access token
- Returns tokens and user info

**Result:** Google account linked to existing user, user logged in via Google.

## Scenario 3: User has Google Login, Later Adds Email Login

**Step 1-3:** Same as Scenario 1 (user already created via Google)

**Later - Email Registration:**
- User later registers with email using `/auth/pre-register` endpoint
- If using same email as Google account, system will reject (email exists)
- For password-based login with same account, user would need to:
  1. Be logged in via Google
  2. Set password through profile/settings page (not shown in code)
  3. Then use email login endpoint

## Account Linkage Analysis

The code handles account linkage through:
