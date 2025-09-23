# Cookie-Based OAuth Authentication Workflow Analysis

## Scenario 1: New User Using Google OAuth Only

**Step 1: User Initiates Google Login**
- User clicks "Login with Google" button
- The frontend calls the backend API - `GET /auth/oauth/{provider}`. The backend code handler_auth_oauth_init.py:
  - Generates random state token with nonce for CSRF and replay protection
  - Stores state token with redirect URI in database
  - Returns Google authorization URL (Something like this - https://accounts.google.com/o/oauth2/v2/auth?client_id=YOUR_CLIENT_ID&redirect_uri=https://your-app.com/callback&response_type=code&scope=openid profile email&state=random32characterstoken:nonce&access_type=offline&prompt=consent)
- Frontend redirects the user to this URL

**Step 2: User Authenticates with Google**
- Google Authorization URL redirects the user to Google consent screen
- User approves access to their Google account
- The authorization URL also had a redirect URI. Google redirects the user back to our app (redirect URI) and also sends the authorization code and state parameters.

**Step 3: Handle OAuth Callback**
- Frontend then calls the backend API - `GET /auth/oauth/{provider}/callback?code=<code>&state=<state>`
- Example = `https://your-frontend-domain.com/oauth/callback?provider=google&code=4/0AeaYSHCgTyl-JmM8x84CqUwmL2_BGYnXkYjZR9...&state=randomStateTokenGenerated:nonce`
- Backend executes `handler_auth_oauth_callback.py`:
  - Verifies state token and nonce for enhanced CSRF and replay protection
  - Validates OAuth session duration (max 10 minutes)
  - Exchanges code for Google access token
  - Retrieves user info from Google API
  - Checks if account exists with this provider ID in the accounts table
   - If user found in accounts table, get the users.id or accounts.user_id and proceed with JWT token creation
   - If user not found in accounts table, check if user with email exists in User Table (check using email)
      - If the user doesn't also exist in the user table
         - Creates new user in users table with Google profile info
         - Create an oauth account in accounts table
         - Links OAuth account to the new user
         - Proceed to create JWT tokens
  - **Creates JWT Access and Refresh Tokens:**
   - JWT access tokens are signed by Kitsa using private keys stored in secrets manager for the specific user.id
   - Access tokens include user context (user_id, email, active_org_id, role, org_type)
   - Refresh tokens are minimal with just user_id and token linking info
   - Creates TokenSession record in database for session tracking
  - **Sets HTTPOnly Secure Cookies:**
   - `kitsa_access_token` cookie (HTTPOnly, Secure in production, SameSite=Lax, 2 hours expiry)
   - `kitsa_refresh_token` cookie (HTTPOnly, Secure in production, SameSite=Lax, 7 days expiry)
  - Returns user info and authentication status to frontend (tokens are in cookies, not response body)

**Result:** New user account created and logged in, linked to Google account. Authentication state managed via secure cookies.

## Scenario 2: Existing Email User Logs in with Google

**Steps 1-2:** Same as Scenario 1

**Step 3: Handle OAuth Callback**
- Same as above until email check
- Backend finds existing user with same email
- Links Google account to existing user in accounts table
- **Creates JWT Access and Refresh Tokens:**
  - Tokens include updated user context with organization data
  - Creates new TokenSession record for this authentication session
- **Sets HTTPOnly Secure Cookies:**
  - `kitsa_access_token` cookie (2 hours expiry)
  - `kitsa_refresh_token` cookie (7 days expiry)
- Returns user info and authentication status

**Result:** Google account linked to existing user, user logged in via Google with cookie-based authentication.

## Scenario 3: User has Google Login, Later Adds Email Login

**Step 1-3:** Same as Scenario 1 (user already created via Google)

**Later - Email Registration:**
- User later registers with email using `/auth/pre-register` endpoint
- If using same email as Google account, system will reject (email exists)
- For password-based login with same account, user would need to:
  1. Be logged in via Google
  2. Set password through profile/settings page (not shown in code)
  3. Then use email login endpoint (`/auth/login`) which also sets the same cookie structure

## Scenario 4: Email/Password Login

**Step 1: User Login Request**
- User submits email and password via `/auth/login` endpoint
- Backend executes `handler_auth_login.py`:
  - Validates email format and password
  - Authenticates user using bcrypt password verification
  - Checks if email is verified (`is_email_verified` flag)

**Step 2: Token Creation and Cookie Setting**
- **Creates JWT Access and Refresh Tokens:**
  - Fetches user's active organization data for token context
  - Generates token pair with device fingerprinting
  - Creates TokenSession record for session tracking
- **Sets HTTPOnly Secure Cookies:**
  - `kitsa_access_token` cookie (2 hours expiry)
  - `kitsa_refresh_token` cookie (7 days expiry)
- Returns user info and authentication status to frontend

**Result:** User authenticated via email/password with same cookie-based session management as OAuth.

## Scenario 5: User Logout

**Single Device Logout** (`/auth/logout`):
- Blacklists current access and refresh tokens
- Marks TokenSession as inactive
- Clears authentication cookies (sets max_age=0)
- User logged out from current device only

**All Devices Logout** (`/auth/logout` with `logout_all_devices: true`):
- Revokes all active TokenSessions for the user
- Blacklists all user tokens in token blacklist
- Clears authentication cookies
- User logged out from all devices

**Emergency Logout** (security endpoint):
- Immediate revocation of all sessions and tokens
- Enhanced logging for security monitoring
- Recommendations for password change and 2FA

## Cookie-Based Authentication System

### Cookie Structure:
- **`kitsa_access_token`**: Contains JWT with user context (user_id, email, org_id, role, etc.)
  - HTTPOnly: true (prevents XSS access)
  - Secure: true in production (HTTPS only)
  - SameSite: "lax" (CSRF protection)
  - Max-Age: 2 hours (7200 seconds)
  - Path: "/" (available to entire app)

- **`kitsa_refresh_token`**: Contains minimal JWT for token refresh
  - HTTPOnly: true 
  - Secure: true in production
  - SameSite: "lax"
  - Max-Age: 7 days (604800 seconds)
  - Path: "/"

### Token Refresh Strategy:
1. **Automatic Refresh**: Frontend calls `/auth/token-status` to check token validity
   - If access token expires within 15 minutes, automatically refreshes
   - New access token set in cookie, same refresh token maintained
   - Session tracking updated with new access token JTI

2. **Session Management**: 
   - TokenSession records track active sessions with JTI mappings
   - Device fingerprinting for additional security
   - Session revocation on logout (single device or all devices)

3. **Security Features**:
   - Token blacklisting for compromised tokens
   - Automatic old token blacklisting during refresh
   - Emergency logout endpoint for security incidents

## Account Linkage Analysis

The system handles account linkage seamlessly through the cookie-based authentication:

**OAuth to Email Linkage:**
- If user exists with email, OAuth account is linked to existing user
- Single user record maintains multiple authentication methods
- Same cookie structure used regardless of login method

**Database Structure:**
- `users` table: Core user information (email, name, verified status)
- `accounts` table: OAuth provider accounts linked to users
- `token_sessions` table: Active session tracking with JTI mappings
- `token_blacklist` table: Invalidated tokens for security

**Cross-Platform Consistency:**
- Same JWT structure and cookie settings for all authentication methods
- Unified session management across OAuth and email/password logins
- Consistent user context in tokens (user_id, org_id, role, permissions)

## Security Features

**Token Security:**
- JWT tokens signed with rotating keys stored in AWS Secrets Manager
- Access tokens include device fingerprinting for session binding
- Automatic token blacklisting during refresh and logout events

**Cookie Security:**
- HTTPOnly cookies prevent XSS token theft
- Secure flag enforces HTTPS in production
- SameSite=Lax provides CSRF protection
- Proper expiration handling with max_age

**Session Management:**
- Device fingerprinting for session validation
- Session tracking with automatic cleanup
- Emergency logout capabilities for security incidents
- Comprehensive audit trail in TokenSession records

**CSRF Protection:**
- State tokens with nonce validation for OAuth flows
- SameSite cookie attributes
- Enhanced state validation with provider verification

This architecture provides a secure, scalable authentication system that works consistently across OAuth and traditional email/password authentication while maintaining user sessions through secure, HTTPOnly cookies.
