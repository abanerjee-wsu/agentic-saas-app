import os
import json
import httpx
import jwt
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI

# Initialize App
app = FastAPI()

# Cache the JWKS (Public Keys) globally to minimize external API calls
jwks_cache = {}

# --- Authentication Logic ---

async def get_clerk_jwks():
    """Fetches and caches the Clerk public keys required for token verification."""
    jwks_url = os.getenv("CLERK_JWKS_URL")
    if not jwks_url:
        print("[ERROR] CLERK_JWKS_URL is missing")
        return None
        
    # Use cached keys if available
    if jwks_cache:
        return jwks_cache

    try:
        # Use httpx for async fetching
        async with httpx.AsyncClient() as client:
            response = await client.get(jwks_url)
            response.raise_for_status()
            keys = response.json()
            jwks_cache.update(keys)
            return keys
    except Exception as e:
        print(f"[ERROR] Failed to fetch JWKS: {e}")
        return None

async def verify_clerk_token(authorization: str = Header(None)):
    """
    Dependency function to extract and verify the Clerk session token from the Authorization header.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or Invalid Authorization Header")

    token = authorization.split(" ")[1]
    jwks = await get_clerk_jwks()
    
    if not jwks:
        raise HTTPException(status_code=500, detail="Server Auth Configuration Error")

    try:
        # Get the public key matching the token's 'kid'
        header = jwt.get_unverified_header(token)
        rsa_key = next((key for key in jwks["keys"] if key["kid"] == header["kid"]), None)
                
        if not rsa_key:
            raise HTTPException(status_code=401, detail="Invalid Token Key ID")

        # Decode and verify the token using the public key
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(rsa_key))
        payload = jwt.decode(token, public_key, algorithms=["RS256"], options={"verify_aud": False})
        
        # Return the decoded payload (user_id, claims, etc.)
        return payload

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token Expired")
    except Exception as e:
        print(f"[AUTH ERROR] Token verification failed: {e}")
        raise HTTPException(status_code=401, detail="Invalid Token")

# --- End Authentication Logic ---

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health_check():
    """Health check endpoint that includes configuration status."""
    return {
        "status": "healthy", 
        "config_ok": bool(os.getenv("CLERK_JWKS_URL") and os.getenv("OPENAI_API_KEY"))
    }


@app.get("/api/idea")
async def generate_idea(user_data: dict = Depends(verify_clerk_token)):
    """
    Generates an idea with OpenAI. Requires successful token verification.
    """
    user_id = user_data.get("sub")
    api_key = os.getenv("OPENAI_API_KEY")
    
    if not api_key:
        raise HTTPException(status_code=500, detail="OpenAI API Key Missing")
        
    print(f"[INFO] Generating idea for user: {user_id}")
    
    # Initialize OpenAI client inside the request handler
    client = OpenAI(api_key=api_key)
    
    prompt = [
        {"role": "user", "content": "Reply with a new business idea for AI Agents, formatted with headings, sub-headings and bullet points"}
    ]

    # Generator function for SSE streaming
    async def event_stream():
        try:
            stream = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=prompt,
                max_tokens=500,
                temperature=0.7,
                stream=True
            )
            for chunk in stream:
                if chunk.choices[0].delta.content is not None:
                    # Escape newlines for SSE format and yield
                    text = chunk.choices[0].delta.content.replace('\n', '\\n')
                    yield f"data: {text}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            print(f"[ERROR] Stream processing error: {e}")
            yield f"data: [ERROR] {str(e)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )

# Vercel Serverless Function Entry Point
handler = app