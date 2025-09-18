# 🛡️ Security Headers & CORS Configuration

## 🎯 **Overview**

This document covers the comprehensive security headers and CORS configuration for the FastAPI backend, ensuring VAPT compliance while maintaining compatibility with CloudFront media routing.

## 🔧 **CORS Configuration**

### **Complete allow_headers**
```python
allow_headers=[
    # Core authentication and content headers
    "Authorization",              # ✅ Required for JWT auth
    "Content-Type",              # ✅ Required for API requests
    "Accept",                    # ✅ Standard HTTP header
    "Origin",                    # ✅ CORS requirement
    "User-Agent",               # ✅ Browser identification
    "X-Requested-With",         # ✅ AJAX detection
    "X-CSRF-Token",             # ✅ CSRF protection
    
    # Security headers for VAPT compliance
    "X-Forwarded-For",          # ✅ Real client IP (security monitoring)
    "X-Real-IP",                # ✅ Client IP forwarding
    "X-Client-IP",              # ✅ Alternative client IP header
    "X-Forwarded-Proto",        # ✅ Protocol forwarding (HTTPS validation)
    "X-Forwarded-Host",         # ✅ Host forwarding
    "X-User-Agent",             # ✅ Real user agent forwarding
    
    # Custom context headers (CloudFront compatible)
    "X-Org-Context",            # ✅ Organization context for caching
    "X-User-Context",           # ✅ User context for caching
    
    # Cache validation and control
    "If-None-Match",            # ✅ ETag validation
    "If-Modified-Since",        # ✅ Last-Modified validation
    "Cache-Control",            # ✅ Cache directives
    "Pragma",                   # ✅ Legacy cache control
    
    # Additional security headers
    "DNT",                      # ✅ Do Not Track
    "X-Content-Type-Options",   # ✅ MIME type security
    "X-Frame-Options"           # ✅ Clickjacking protection
]
```

### **Complete expose_headers**
```python
expose_headers=[
    # Authentication headers
    "Set-Cookie",               # ✅ Auth cookies
    "X-Token-Refreshed",        # ✅ Token refresh indicator
    "X-Token-Expires-In",       # ✅ Token expiration info
    
    # Rate limiting (future VAPT requirement)
    "X-RateLimit-Remaining",    # ✅ Rate limit status
    "X-RateLimit-Reset",        # ✅ Rate limit reset time
    
    # Context headers for debugging
    "X-Org-Context",            # ✅ Organization context
    "X-User-Context",           # ✅ User context
    
    # Cache headers
    "ETag",                     # ✅ Cache validation
    "Last-Modified",            # ✅ Modification time
    "Cache-Control",            # ✅ Cache directives
    "Expires",                  # ✅ Cache expiration
    
    # Security headers for debugging
    "X-Content-Type-Options",   # ✅ MIME security status
    "X-Frame-Options",          # ✅ Frame options status
    "X-XSS-Protection"          # ✅ XSS protection status
]
```

## 🛡️ **Security Headers Middleware**

### **Implementation (main.py)**
```python
from _common.common.security.headers import SecurityHeadersMiddleware

# Add security headers middleware
app.add_middleware(SecurityHeadersMiddleware)
```

### **Security Headers Added**
```python
# VAPT Compliance Headers
"X-Content-Type-Options": "nosniff"           # Prevent MIME sniffing
"X-Frame-Options": "DENY"                     # Prevent clickjacking
"X-XSS-Protection": "1; mode=block"           # XSS protection
"Strict-Transport-Security": "max-age=31536000; includeSubDomains"  # HTTPS enforcement
"Referrer-Policy": "strict-origin-when-cross-origin"  # Referrer control
"Content-Security-Policy": "default-src 'self'"       # CSP basic policy
```

## 🔒 **Authentication Security**

### **JWT-Based Context**
- **Short-lived access tokens**: 15-30 minutes
- **Long-lived refresh tokens**: 7-30 days
- **Context extraction**: User ID and Organization ID from JWT
- **No session cookies**: Stateless authentication

### **Media Route Security**
```python
# Manual context header setting for media routes
async def set_context_headers(response, user_context):
    if user_context.get("user_id"):
        response.headers["X-User-Context"] = str(user_context["user_id"])
    if user_context.get("active_org_id"):
        response.headers["X-Org-Context"] = str(user_context["active_org_id"])
```

## 🚦 **Access Control Patterns**

### **1. Public Access** (No authentication)
```python
# Direct S3 access through CloudFront
# CORS: allow_origins=["*"], allow_credentials=False
```

### **2. Authenticated Access** (Login required)
```python
# Validation: Valid JWT token
# Context: User ID extracted from token
# Authorization: Any logged-in user can access any authenticated content
# CORS: Specific origins, credentials=True
```

### **3. Organization Access** (Org membership required)
```python
# Validation: Valid JWT + org membership
# Context: User ID + Organization ID
# Authorization: User must belong to requested organization
```

### **4. Private Access** (Owner only)
```python
# Validation: Valid JWT + ownership check
# Context: User ID verification
# Authorization: User must own the requested resource
```

## 🔍 **VAPT Compliance Features**

### **1. Security Headers Coverage**
- ✅ **Content Security**: `X-Content-Type-Options`, `Content-Security-Policy`
- ✅ **Frame Protection**: `X-Frame-Options`
- ✅ **XSS Protection**: `X-XSS-Protection`
- ✅ **Transport Security**: `Strict-Transport-Security`
- ✅ **Referrer Control**: `Referrer-Policy`

### **2. Client IP Tracking**
- ✅ **Multiple Headers**: `X-Forwarded-For`, `X-Real-IP`, `X-Client-IP`
- ✅ **Protocol Validation**: `X-Forwarded-Proto`
- ✅ **Host Validation**: `X-Forwarded-Host`

### **3. Request Monitoring**
- ✅ **CSRF Protection**: `X-CSRF-Token` header support
- ✅ **Rate Limiting Ready**: Headers prepared for future implementation
- ✅ **Context Tracking**: User and organization context in headers

### **4. Privacy Controls**
- ✅ **Do Not Track**: `DNT` header support
- ✅ **Cookie Security**: Secure, HttpOnly, SameSite attributes
- ✅ **CORS Credentials**: Controlled cross-origin access

## 🧪 **Testing Security Configuration**

### **CORS Preflight Test**
```bash
curl -X OPTIONS \
     -H "Origin: https://dev.kitsa.site" \
     -H "Access-Control-Request-Headers: Authorization,X-Org-Context" \
     "https://your-api-domain.com/api/test"
```

### **Security Headers Test**
```bash
curl -I "https://your-api-domain.com/api/user/profile" \
     -H "Authorization: Bearer your-token"
```

### **Context Headers Test**
```bash
curl -H "Authorization: Bearer your-token" \
     -H "X-Org-Context: 123" \
     "https://your-api-domain.com/api/user/profile" \
     -v
```

## 📊 **Request Flow Security**

### **Direct API Requests**
```
Frontend → FastAPI
├── Security: All VAPT headers validated
├── CORS: Comprehensive header allowlist
├── Auth: JWT validation + context extraction
└── Response: Security headers + context info
```

### **CloudFront Media Requests**
```
Frontend → CloudFront → FastAPI
├── Security: Headers forwarded via ALL_VIEWER
├── CORS: Same validation as direct requests
├── Auth: JWT validation + ownership checks
└── Response: Security + cache headers
```

## ✅ **Security Checklist**

- ✅ **CORS Configuration**: Comprehensive and VAPT compliant
- ✅ **Security Headers**: All major security headers implemented
- ✅ **Authentication**: JWT-based with proper validation
- ✅ **Authorization**: Role-based access control (user/org/private)
- ✅ **Context Tracking**: User and organization context in headers
- ✅ **Rate Limiting Ready**: Headers prepared for future implementation
- ✅ **CloudFront Compatible**: All headers work with media routing
- ✅ **Privacy Compliant**: DNT and cookie security implemented

This configuration provides enterprise-grade security while maintaining full functionality across all access patterns! 🛡️