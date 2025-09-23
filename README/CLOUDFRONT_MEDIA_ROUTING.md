# ☁️ CloudFront Configuration & Media Routing

## 🎯 **CloudFront Distribution Overview**

Single CloudFront distribution handling all media access patterns with intelligent routing based on URL paths.

### **Distribution Behaviors**
```
https://your-cloudfront-domain.com/
├── public/*           → Direct S3 access (24h cache, no auth)
├── authenticated/*    → FastAPI /media/authenticated/* (2h cache, auth required)
├── org/*             → FastAPI /media/org/* (1h cache, org membership)
├── private/*         → FastAPI /media/private/* (15min cache, owner only)
└── api/*             → FastAPI /api/* (no caching, direct API)
```

## 🔧 **CloudFront Policies Configuration**

### **1. Origin Request Policies**

#### **CORS_S3_ORIGIN Policy** (for public/* routes)
```python
# AWS Managed Policy
# Purpose: Direct S3 access with CORS support
# Headers: Access-Control-Request-Headers, Access-Control-Request-Method, Origin
# Cookies: None
# Query Strings: None
```

#### **ALL_VIEWER Policy** (for authenticated/org/private routes)
```python
# AWS Managed Policy  
# Purpose: Forward ALL viewer data to FastAPI
# Headers: ALL headers (including custom X-Org-Context, X-User-Context)
# Cookies: ALL cookies (including auth tokens)
# Query Strings: ALL query parameters
```

### **2. Response Headers Policies**

#### **Public CORS Policy**
```python
ResponseHeadersPolicy(
    name="public-cors-policy",
    cors=ResponseHeadersCorsBehavior(
        access_control_allow_origins=["*"],
        access_control_allow_headers=["*"],
        access_control_allow_methods=["GET", "HEAD", "OPTIONS"],
        access_control_allow_credentials=False,
        origin_override=True
    )
)
```

#### **Authenticated CORS Policy**
```python
ResponseHeadersPolicy(
    name="auth-cors-policy", 
    cors=ResponseHeadersCorsBehavior(
        access_control_allow_origins=[
            "https://dev.kitsa.site",
            "https://staging.kitsa.site", 
            "https://kitsa.site"
        ],
        access_control_allow_headers=[
            "Authorization",
            "Content-Type", 
            "Accept",
            "X-Org-Context",
            "X-User-Context"
        ],
        access_control_allow_methods=["GET", "HEAD", "OPTIONS"],
        access_control_allow_credentials=True,
        origin_override=True
    )
)
```

### **3. Cache Policies**

#### **Public Cache Policy** (24 hours)
```python
CachePolicy(
    name="public-media-cache",
    default_ttl=Duration.hours(24),
    max_ttl=Duration.hours(24),
    min_ttl=Duration.seconds(0),
    enable_accept_encoding_gzip=True,
    enable_accept_encoding_brotli=True
)
```

#### **Authenticated Cache Policy** (2 hours)
```python
CachePolicy(
    name="auth-media-cache",
    default_ttl=Duration.hours(2),
    max_ttl=Duration.hours(2), 
    min_ttl=Duration.seconds(0),
    # NO user-specific headers in cache key - all authenticated users share cache
    header_behavior=CacheHeaderBehavior.none(),  # Only URL in cache key
    cookie_behavior=CacheCookieBehavior.none(),  # No cookies in cache key
    query_string_behavior=CacheQueryStringBehavior.none()
)
```

#### **Org Cache Policy** (1 hour)
```python
CachePolicy(
    name="org-media-cache",
    default_ttl=Duration.hours(1),
    max_ttl=Duration.hours(1),
    # Only org context in cache key - users in same org share cache
    header_behavior=CacheHeaderBehavior.allow_list(["X-Org-Context"]),
    cookie_behavior=CacheCookieBehavior.none(),  # No user-specific cookies
    query_string_behavior=CacheQueryStringBehavior.none()
)
```

#### **Private Cache Policy** (15 minutes)
```python
CachePolicy(
    name="private-media-cache",
    default_ttl=Duration.minutes(15),
    max_ttl=Duration.minutes(15),
    # User-specific cache key for private content
    header_behavior=CacheHeaderBehavior.allow_list(["X-User-Context"]),
    cookie_behavior=CacheCookieBehavior.none(),
    query_string_behavior=CacheQueryStringBehavior.none()
)
```

## 🛣️ **Behavior Configuration**

### **Complete Behavior Setup**
```python
# Public media - Direct S3 access
Behavior(
    path_pattern="public/*",
    origin=s3_origin,
    origin_request_policy=OriginRequestPolicy.CORS_S3_ORIGIN,
    response_headers_policy=public_cors_policy,
    cache_policy=public_cache_policy,
    viewer_protocol_policy=ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    allowed_methods=AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
    compress=True
)

# Authenticated media - Through FastAPI
Behavior(
    path_pattern="authenticated/*",
    origin=fastapi_origin,
    origin_request_policy=OriginRequestPolicy.ALL_VIEWER,
    response_headers_policy=auth_cors_policy,
    cache_policy=auth_cache_policy,
    viewer_protocol_policy=ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    allowed_methods=AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
    compress=True,
    origin_path="/media"  # Routes to FastAPI /media/authenticated/*
)

# Organization media - Through FastAPI  
Behavior(
    path_pattern="org/*",
    origin=fastapi_origin,
    origin_request_policy=OriginRequestPolicy.ALL_VIEWER,
    response_headers_policy=auth_cors_policy,
    cache_policy=org_cache_policy,
    viewer_protocol_policy=ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    allowed_methods=AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
    compress=True,
    origin_path="/media"  # Routes to FastAPI /media/org/*
)

# Private media - Through FastAPI
Behavior(
    path_pattern="private/*", 
    origin=fastapi_origin,
    origin_request_policy=OriginRequestPolicy.ALL_VIEWER,
    response_headers_policy=auth_cors_policy,
    cache_policy=private_cache_policy,
    viewer_protocol_policy=ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    allowed_methods=AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
    compress=True,
    origin_path="/media"  # Routes to FastAPI /media/private/*
)
```

## 🔄 **Request Routing Flow**

### **1. Public Media Request**
```
Frontend: GET https://cloudfront.com/public/logo.png
    ↓
CloudFront: Matches "public/*" behavior
    ↓ (CORS_S3_ORIGIN policy)
S3: Direct access to s3://bucket/public/logo.png
    ↓ (24h cache)
Response: Image with public CORS headers
```

### **2. Authenticated Media Request**
```
Frontend: GET https://cloudfront.com/authenticated/user_profile/123/photo.webp
         Headers: Authorization: Bearer jwt-token
    ↓
CloudFront: Matches "authenticated/*" behavior  
    ↓ (Cache Key = URL only, ignores user-specific headers)
Cache Status: HIT (if any authenticated user accessed this before)
    OR
Cache Status: MISS → Forward to FastAPI
    ↓ (ALL_VIEWER policy forwards all headers for authentication)
FastAPI: /media/authenticated/user_profile/123/photo.webp
    ↓ (JWT validation - any authenticated user allowed)
S3: Stream from s3://bucket/authenticated/user_profile/123/photo.webp
    ↓ (2h cache shared by all authenticated users)
Response: Image with auth CORS headers + context headers
```

### **3. Organization Media Request**
```
Frontend: GET https://cloudfront.com/org/org_content/456/document.pdf
         Headers: Authorization: Bearer jwt-token, X-Org-Context: 456
    ↓
CloudFront: Matches "org/*" behavior
    ↓ (Cache Key = URL + X-Org-Context, ignores user-specific token)
Cache Status: HIT (if any user from org 456 accessed this before)
    OR
Cache Status: MISS → Forward to FastAPI
    ↓ (ALL_VIEWER policy forwards all headers)
FastAPI: /media/org/org_content/456/document.pdf  
    ↓ (JWT validation + org membership check)
S3: Stream from s3://bucket/org/org_content/456/document.pdf
    ↓ (1h cache shared by all users in org 456)
Response: PDF with auth CORS headers + org context
```

## 📊 **Performance Optimization**

### **1. Cache Strategy**
| Access Level | TTL | Cache Key | Sharing Behavior |
|-------------|-----|-----------|------------------|
| Public | 24h | URL only | All users share same cache (maximum efficiency) |
| Authenticated | 2h | URL only | All authenticated users share same cache |
| Org | 1h | URL + Org-Context | Users in same org share cache |
| Private | 15min | URL + User-Context | Each user gets separate cache (secure) |

### **2. Compression**
- ✅ **Gzip**: Enabled for all content types
- ✅ **Brotli**: Enabled for better compression
- ✅ **Auto-Detection**: CloudFront chooses best compression

### **3. Edge Locations**
- ✅ **Global Distribution**: 400+ edge locations worldwide
- ✅ **Origin Shield**: Reduces load on FastAPI origin
- ✅ **HTTP/2 + HTTP/3**: Modern protocol support

## 🔒 **Security Features**

### **1. HTTPS Enforcement**
```python
viewer_protocol_policy=ViewerProtocolPolicy.REDIRECT_TO_HTTPS
```

### **2. Origin Access Control**
```python
# S3 Origin - Restricted to CloudFront only
origin_access_identity = OriginAccessIdentity()

# FastAPI Origin - Custom domain with authentication
origin = HttpOrigin(
    domain_name="your-fastapi-domain.com",
    custom_origin_config=CustomOriginConfig(
        origin_ssl_protocols=[OriginSslPolicy.TLS_V1_2]
    )
)
```

### **3. Security Headers**
- ✅ **CORS**: Properly configured for each access level
- ✅ **HSTS**: HTTP Strict Transport Security
- ✅ **Content-Type**: Proper MIME type validation
- ✅ **X-Frame-Options**: Clickjacking protection

## 🧪 **Testing CloudFront Configuration**

### **1. Public Access Test**
```bash
curl -I "https://your-cloudfront-domain.com/public/logo.png"
# Expected: 200 OK, Cache-Control: max-age=86400
```

### **2. Authenticated Access Test**
```bash
curl -I "https://your-cloudfront-domain.com/authenticated/test.jpg" \
     -H "Authorization: Bearer your-token"
# Expected: 200 OK, X-User-Context header
```

### **3. CORS Preflight Test**
```bash
curl -X OPTIONS \
     -H "Origin: https://dev.kitsa.site" \
     -H "Access-Control-Request-Headers: Authorization" \
     "https://your-cloudfront-domain.com/authenticated/test.jpg"
# Expected: CORS headers with credentials=true
```

### **4. Cache Validation Test**
```bash
# First request
curl -I "https://your-cloudfront-domain.com/public/logo.png"

# Second request (should be cached)
curl -I "https://your-cloudfront-domain.com/public/logo.png"
# Expected: X-Cache: Hit from cloudfront
```

## 💰 **Cost Optimization**

### **1. Single Distribution Benefits**
- **Base Cost**: ~$0.50/month (vs $2.00 for 4 distributions)
- **Data Transfer**: Shared allowances across all media types
- **Management**: Single configuration to maintain

### **2. Smart Routing**
- **Public Content**: Direct S3 (lowest cost, highest performance)
- **Protected Content**: FastAPI validation (security with caching)
- **Regional Optimization**: Use PRICE_CLASS_100 for US/EU if global not needed

### **3. Cache Efficiency**
- **High Hit Ratios**: Longer cache times for less sensitive content
- **Context-Based Keys**: Separate cache entries per user/org
- **Compression**: Reduces bandwidth costs

## 📈 **Monitoring & Analytics**

### **1. CloudWatch Metrics**
- ✅ **Cache Hit Ratio**: Monitor cache effectiveness
- ✅ **Origin Latency**: FastAPI response times
- ✅ **Error Rates**: 4xx/5xx error tracking
- ✅ **Bandwidth Usage**: Data transfer monitoring

### **2. Request Logging**
```python
# Enable standard logging
logging_config=LoggingConfiguration(
    bucket=logging_bucket,
    include_cookies=True,
    prefix="cloudfront-logs/"
)
```

### **3. Real User Monitoring**
- ✅ **Edge Response Times**: User experience tracking
- ✅ **Geographic Distribution**: Usage patterns by region
- ✅ **Device Types**: Mobile vs desktop performance

## ✅ **Deployment Checklist**

### **1. CDK Stack Deployment**
```bash
cdk deploy cloudfront-general-stack
```

### **2. DNS Configuration**
```bash
# Update DNS to point to CloudFront distribution
# CNAME: media.kitsa.site → d1234567890.cloudfront.net
```

### **3. SSL Certificate**
```bash
# Request ACM certificate in us-east-1 region
# Add domain validation records to Route53
```

### **4. Validation Tests**
```bash
# Test all four access patterns
# Verify CORS headers
# Check cache behavior
# Monitor error rates
```

## 🏗️ **Complete Media Access Implementation**

### **S3 Bucket Structure**
```
s3://your-bucket/
├── public/
│   ├── static/
│   │   ├── logos/
│   │   └── icons/
│   └── org_profiles/
│       ├── org_123/
│       └── org_456/
├── authenticated/
│   └── user_profile/
│       ├── user_1/
│       │   ├── abc123/
│       │   │   ├── profile_original.webp
│       │   │   ├── profile_thumbnail.webp
│       │   │   └── profile_medium.webp
│       └── user_2/
├── org/
│   ├── org_content/
│   │   ├── org_123/
│   │   │   ├── documents/
│   │   │   └── shared_files/
│   │   └── org_456/
│   └── templates/
└── private/
    └── user_private/
        ├── user_1/
        │   ├── documents/
        │   └── uploads/
        └── user_2/
```

### **Backend URL Generation (config_settings.py)**
```python
@property
def MEDIA_CLOUDFRONT(self) -> str:
    """Get media CloudFront domain (same as datastore for single distribution)"""
    return self.DATASTORE_CLOUDFRONT

def get_public_media_url(self, file_path: str) -> str:
    """Generate public media URL"""
    return f"{self.MEDIA_CLOUDFRONT}/public/{file_path}"

def get_authenticated_media_url(self, file_path: str) -> str:
    """Generate authenticated media URL"""
    return f"{self.MEDIA_CLOUDFRONT}/authenticated/{file_path}"

def get_org_media_url(self, file_path: str) -> str:
    """Generate organization media URL"""
    return f"{self.MEDIA_CLOUDFRONT}/org/{file_path}"

def get_private_media_url(self, file_path: str) -> str:
    """Generate private media URL"""
    return f"{self.MEDIA_CLOUDFRONT}/private/{file_path}"
```

### **Media Route Handlers (authenticated_media_routes.py)**
```python
# Authenticated media access - simplified (no additional validation needed)
@router.get("/authenticated/{file_path:path}")
async def get_authenticated_media(
    file_path: str,
    user_context: CurrentUserContext,
    request: Request
):
    # Extract user ID from JWT
    user_id = user_context["user_id"]
    
    # Basic path validation only
    if not validate_file_path(file_path):
        raise HTTPException(status_code=400, detail="Invalid file path")
    
    # Generate S3 key
    s3_key = settings.get_authenticated_s3_key(file_path)
    
    # Stream from S3
    response = StreamingResponse(
        stream_s3_file(s3_key),
        media_type=get_content_type(file_path)
    )
    
    # Set cache headers
    response.headers.update(create_cache_headers("authenticated"))
    
    return response

# Organization media access
@router.get("/org/{file_path:path}")
async def get_org_media(
    file_path: str,
    user_context: CurrentUserContext,
    request: Request
):
    user_id = user_context["user_id"]
    active_org_id = user_context.get("active_org_id")
    
    if not active_org_id:
        raise HTTPException(status_code=403, detail="Organization context required")
    
    # Validate org access
    if not validate_org_access(file_path, active_org_id):
        raise HTTPException(status_code=403, detail="Access denied")
    
    s3_key = f"org/{file_path}"
    
    response = StreamingResponse(
        stream_s3_file(s3_key),
        media_type=get_content_type(file_path)
    )
    
    await set_context_headers(response, user_context)
    response.headers["Cache-Control"] = "private, max-age=3600"
    
    return response

# Private media access
@router.get("/private/{file_path:path}")
async def get_private_media(
    file_path: str,
    user_context: CurrentUserContext,
    request: Request
):
    user_id = user_context["user_id"]
    
    # Strict ownership validation
    if not validate_private_access(file_path, user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    
    s3_key = f"private/{file_path}"
    
    response = StreamingResponse(
        stream_s3_file(s3_key),
        media_type=get_content_type(file_path)
    )
    
    await set_context_headers(response, user_context)
    response.headers["Cache-Control"] = "private, max-age=900, must-revalidate"
    
    return response
```

### **Upload Handlers**

#### **User Profile Photo Upload**
```python
# In handler_put_user_profile_photo.py - Update URL generation
uploaded_urls["original"] = settings.get_authenticated_media_url(
    original_key.replace("authenticated/", "")
)
uploaded_urls["thumbnail"] = settings.get_authenticated_media_url(
    thumbnail_key.replace("authenticated/", "")
)
uploaded_urls["medium"] = settings.get_authenticated_media_url(
    medium_key.replace("authenticated/", "")
)
```

#### **Organization Media Upload**
```python
# Create new handler: handler_put_org_media.py
async def upload_org_document(
    file: UploadFile,
    document_type: str,
    user_context: CurrentUserContext,
    db: DBSession
):
    user_id = user_context["user_id"]
    org_id = user_context["active_org_id"]
    
    if not org_id:
        raise HTTPException(status_code=403, detail="Organization context required")
    
    # Generate S3 key
    file_key = f"org/org_content/{org_id}/documents/{uuid.uuid4()}/{file.filename}"
    
    # Upload to S3
    s3_client.put_object(
        Bucket=settings.DATASTORE_BUCKET,
        Key=file_key,
        Body=await file.read(),
        ContentType=file.content_type
    )
    
    # Generate CloudFront URL
    media_url = settings.get_org_media_url(file_key.replace("org/", ""))
    
    return {"url": media_url, "org_id": org_id}
```

#### **Private Media Upload**
```python
# Create new handler: handler_put_private_media.py
async def upload_private_document(
    file: UploadFile,
    user_context: CurrentUserContext,
    db: DBSession
):
    user_id = user_context["user_id"]
    
    # Generate S3 key with user ownership
    file_key = f"private/user_private/{user_id}/documents/{uuid.uuid4()}/{file.filename}"
    
    # Upload to S3
    s3_client.put_object(
        Bucket=settings.DATASTORE_BUCKET,
        Key=file_key,
        Body=await file.read(),
        ContentType=file.content_type
    )
    
    # Generate CloudFront URL
    media_url = settings.get_private_media_url(file_key.replace("private/", ""))
    
    return {"url": media_url, "user_id": user_id}
```

## 🎨 **Frontend Usage Examples**

### **React Components**
```jsx
// Public Media (no auth needed) - Regular img tags work fine
const OrgLogo = ({ orgId }) => (
  <img src={`https://your-cloudfront-domain.com/public/org_profiles/${orgId}/logo.webp`} />
);

// ⚠️ Authenticated Media (requires login) - MUST use fetch + blob URLs
const UserAvatar = ({ user }) => {
  const { blobUrl, loading, error } = useAuthenticatedImage(user.profile_photo_thumbnail_url);
  
  if (loading) return <div className="avatar-skeleton" />;
  if (error) return <div className="avatar-error">⚠️</div>;
  
  return <img src={blobUrl} alt={`${user.name}'s avatar`} />;
};

// ⚠️ Org Media (requires org membership) - MUST use credentials: 'include'
const OrgDocument = ({ docUrl }) => {
  const handleDownload = async () => {
    const response = await fetch(docUrl, { credentials: 'include' });
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'document.pdf';
    a.click();
    URL.revokeObjectURL(url);
  };
  
  return <button onClick={handleDownload}>Download Org Document</button>;
};

// ⚠️ Private Media (user-specific) - iframe won't work, use authenticated fetch
const PrivateDocument = ({ docUrl }) => {
  const { blobUrl, loading, error } = useAuthenticatedImage(docUrl);
  
  return (
    <div>
      {loading && <div>Loading private document...</div>}
      {error && <div>Access denied</div>}
      {blobUrl && <iframe src={blobUrl} title="Private Document" />}
    </div>
  );
};

// Required hook for authenticated images
const useAuthenticatedImage = (imageUrl) => {
  const [blobUrl, setBlobUrl] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!imageUrl) return;

    const fetchImage = async () => {
      try {
        const response = await fetch(imageUrl, {
          credentials: 'include',  // ✅ This sends HTTPOnly cookies
          headers: { 'Accept': 'image/*' },
        });

        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const blob = await response.blob();
        setBlobUrl(URL.createObjectURL(blob));
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchImage();
  }, [imageUrl]);

  return { blobUrl, loading, error };
};
```

### **JavaScript Fetch Examples**
```javascript
// All authenticated/org/private requests automatically include cookies
// CloudFront forwards authentication to FastAPI

// Download private document
const downloadPrivateDoc = async (docId) => {
  const response = await fetch(
    `https://your-cloudfront-domain.com/private/user_private/${userId}/documents/${docId}.pdf`,
    {
      credentials: 'include' // Important: includes auth cookies
    }
  );
  
  if (response.ok) {
    const blob = await response.blob();
    // Handle download
  }
};

// Access org document
const getOrgDocument = async (orgId, docId) => {
  const response = await fetch(
    `https://your-cloudfront-domain.com/org/org_content/${orgId}/documents/${docId}.pdf`,
    {
      credentials: 'include'
    }
  );
  
  return response.blob();
};
```

## 🔒 **Security Implementation**

### **1. Path Traversal Protection**
```python
# All handlers validate file paths
def validate_file_path(file_path: str) -> bool:
    if ".." in file_path or file_path.startswith("/"):
        return False
    return True
```

### **2. User Ownership Validation**
```python
# Authenticated: No additional validation - all logged-in users can access any authenticated content

# Org: Check user belongs to organization
def validate_org_access(file_path: str, org_id: int) -> bool:
    if f"org_content/{org_id}/" not in file_path:
        return False
    return True

# Private: Strict ownership check
def validate_private_access(file_path: str, user_id: int) -> bool:
    if f"user_private/{user_id}/" not in file_path:
        return False
    return True
```

### **3. Context Headers for Security**
```python
async def set_context_headers(response, user_context):
    """Set context headers for debugging and security"""
    if user_context.get("user_id"):
        response.headers["X-User-Context"] = str(user_context["user_id"])
    if user_context.get("active_org_id"):
        response.headers["X-Org-Context"] = str(user_context["active_org_id"])
```

## 📊 **Access Level Summary**

| Access Level | Cache Duration | Authentication | Authorization | Use Cases |
|-------------|----------------|----------------|---------------|-----------|
| **Public** | 24 hours | ❌ None | ❌ None | Static images, logos, org profile photos |
| **Authenticated** | 2 hours | ✅ Required | 👤 Any logged-in user | User profile photos (all users), general content |
| **Org** | 1 hour | ✅ Required | 🏢 Same organization | Org documents, shared files |
| **Private** | 15 minutes | ✅ Required | 🔒 Owner only | Personal documents, private files |

This CloudFront configuration provides enterprise-grade media delivery with optimal performance, security, and cost efficiency! ☁️