
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
import psycopg2
from psycopg2.extras import RealDictCursor
import redis
import json
import os
from dotenv import load_dotenv
from datetime import datetime
import random
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="BuildPrice API",
    version="1.0.0",
    description="Construction Materials Price Comparison API",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware - allows frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database configuration
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': os.getenv('DB_PORT', '5432'),
    'database': os.getenv('DB_NAME', 'buildprice'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', '')
}

# Redis connection
try:
    redis_client = redis.Redis(
        host=os.getenv('REDIS_HOST', 'localhost'),
        port=int(os.getenv('REDIS_PORT', '6379')),
        db=0,
        decode_responses=True,
        socket_connect_timeout=5
    )
    redis_client.ping()
    logger.info("✅ Redis connected")
except Exception as e:
    logger.warning(f"⚠️  Redis not available: {e}")
    redis_client = None

# ============================================================================
# DATABASE FUNCTIONS
# ============================================================================

def get_db():
    """Get database connection"""
    try:
        return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)
    except Exception as e:
        logger.error(f"Database connection error: {e}")
        raise

def init_database():
    """Initialize database schema"""
    logger.info("🔧 Initializing database schema...")
    conn = get_db()
    cur = conn.cursor()
    
    try:
        # Create suppliers table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS suppliers (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                name VARCHAR(255) NOT NULL UNIQUE,
                domain VARCHAR(255) NOT NULL,
                reputation_score INTEGER CHECK (reputation_score >= 0 AND reputation_score <= 100),
                delivery_zones JSONB,
                shipping_policies JSONB,
                return_policies JSONB,
                active BOOLEAN DEFAULT true,
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            );
        """)
        
        # Create materials table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS materials (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                name VARCHAR(500) NOT NULL,
                brand VARCHAR(255),
                model_sku VARCHAR(255),
                trade VARCHAR(100) NOT NULL,
                category VARCHAR(255) NOT NULL,
                normalized_attributes JSONB,
                keywords TEXT[],
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            );
            
            CREATE INDEX IF NOT EXISTS idx_materials_trade ON materials(trade);
            CREATE INDEX IF NOT EXISTS idx_materials_keywords ON materials USING GIN(keywords);
            CREATE INDEX IF NOT EXISTS idx_materials_name_trgm ON materials USING GIN(name gin_trgm_ops);
        """)
        
        # Enable trigram extension for better text search
        cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
        
        # Create listings table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS listings (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                material_id UUID REFERENCES materials(id) ON DELETE CASCADE,
                supplier_id UUID REFERENCES suppliers(id) ON DELETE CASCADE,
                url TEXT NOT NULL,
                base_price_cents INTEGER NOT NULL,
                list_price_cents INTEGER,
                currency VARCHAR(3) DEFAULT 'USD',
                unit VARCHAR(50) DEFAULT 'each',
                image_url TEXT,
                availability VARCHAR(50) DEFAULT 'in_stock',
                shipping_cost_cents INTEGER DEFAULT 0,
                bulk_pricing BOOLEAN DEFAULT false,
                delivery_eta VARCHAR(100),
                last_scraped_at TIMESTAMP DEFAULT NOW(),
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW(),
                UNIQUE(material_id, supplier_id)
            );
            
            CREATE INDEX IF NOT EXISTS idx_listings_material ON listings(material_id);
            CREATE INDEX IF NOT EXISTS idx_listings_supplier ON listings(supplier_id);
            CREATE INDEX IF NOT EXISTS idx_listings_price ON listings(base_price_cents);
        """)
        
        conn.commit()
        logger.info("✅ Database schema initialized")
        
    except Exception as e:
        logger.error(f"❌ Database initialization error: {e}")
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

def seed_database():
    """Seed database with initial data"""
    conn = get_db()
    cur = conn.cursor()
    
    try:
        # Check if already seeded
        cur.execute("SELECT COUNT(*) FROM suppliers")
        if cur.fetchone()['count'] > 0:
            logger.info("✅ Database already seeded")
            return
        
        logger.info("🌱 Seeding database with sample data...")
        
        # Insert suppliers
        suppliers = [
            ('Home Depot Pro', 'homedepot.com', 82),
            ('Grainger', 'grainger.com', 89),
            ('Ferguson', 'ferguson.com', 88),
            ('Fastenal', 'fastenal.com', 85),
            ('White Cap', 'whitecap.com', 91),
            ("Lowe's Pro", 'lowes.com', 80),
            ('McMaster-Carr', 'mcmaster.com', 94),
            ('Hilti', 'hilti.com', 93)
        ]
        
        for name, domain, reputation in suppliers:
            cur.execute("""
                INSERT INTO suppliers (name, domain, reputation_score)
                VALUES (%s, %s, %s)
            """, (name, domain, reputation))
        
        # Insert sample materials
        materials = [
            ('Square D QO120 20A Circuit Breaker', 'Square D', 'QO120', 'Electrical', 'Circuit Protection', ['breaker', 'circuit', '20a', 'electrical']),
            ('Siemens Q120 20 Amp Single Pole Breaker', 'Siemens', 'Q120', 'Electrical', 'Circuit Protection', ['breaker', 'circuit', '20a', 'electrical', 'siemens']),
            ('Eaton BR120 20A Circuit Breaker', 'Eaton', 'BR120', 'Electrical', 'Circuit Protection', ['breaker', 'circuit', '20a', 'electrical', 'eaton']),
            ('3/4" PEX Tubing Red 100ft', 'Uponor', 'PEX-RED-3/4', 'Plumbing', 'Pipe', ['pex', 'pipe', 'tubing', 'plumbing', 'red']),
            ('1/2" PEX Tubing Blue 100ft', 'Uponor', 'PEX-BLUE-1/2', 'Plumbing', 'Pipe', ['pex', 'pipe', 'tubing', 'plumbing', 'blue']),
            ('3/4" Copper Pipe Type L 10ft', 'Mueller', 'CU-L-3/4', 'Plumbing', 'Pipe', ['copper', 'pipe', 'plumbing']),
            ('1/2" Copper Pipe Type M 10ft', 'Mueller', 'CU-M-1/2', 'Plumbing', 'Pipe', ['copper', 'pipe', 'plumbing']),
            ('3/4" PEX Elbow Fitting', 'SharkBite', 'SB-ELBOW-3/4', 'Plumbing', 'Pipe Fittings', ['fitting', 'elbow', 'pex', 'plumbing', 'pipe']),
            ('1/2" PEX Tee Fitting', 'SharkBite', 'SB-TEE-1/2', 'Plumbing', 'Pipe Fittings', ['fitting', 'tee', 'pex', 'plumbing', 'pipe']),
            ('#4 Grade 60 Rebar 1/2" 20ft', 'Various', '#4-G60', 'Framing', 'Structural Steel', ['rebar', 'steel', 'framing', '#4']),
            ('#5 Grade 60 Rebar 5/8" 20ft', 'Various', '#5-G60', 'Framing', 'Structural Steel', ['rebar', 'steel', 'framing', '#5']),
            ('2x4x8 SPF Stud', 'Various', '2X4X8-SPF', 'Framing', 'Dimensional Lumber', ['lumber', '2x4', 'stud', 'framing', 'wood']),
            ('2x6x8 SPF Stud', 'Various', '2X6X8-SPF', 'Framing', 'Dimensional Lumber', ['lumber', '2x6', 'stud', 'framing', 'wood']),
            ('2x4x10 SPF Board', 'Various', '2X4X10-SPF', 'Framing', 'Dimensional Lumber', ['lumber', '2x4', 'board', 'framing', 'wood']),
            ('R-19 Fiberglass Insulation 15x93', 'Owens Corning', 'R19-FG', 'HVAC', 'Insulation', ['insulation', 'fiberglass', 'r19', 'hvac']),
            ('R-13 Fiberglass Insulation 15x93', 'Owens Corning', 'R13-FG', 'HVAC', 'Insulation', ['insulation', 'fiberglass', 'r13', 'hvac']),
            ('1/2" EMT Conduit 10ft', 'Allied', 'EMT-1/2-10', 'Electrical', 'Conduit & Fittings', ['conduit', 'emt', 'electrical', 'pipe']),
            ('3/4" EMT Conduit 10ft', 'Allied', 'EMT-3/4-10', 'Electrical', 'Conduit & Fittings', ['conduit', 'emt', 'electrical', 'pipe']),
            ('12/2 Romex NM-B Wire 250ft', 'Southwire', 'ROMEX-12/2', 'Electrical', 'Wire & Cable', ['wire', 'cable', 'romex', 'electrical']),
            ('14/2 Romex NM-B Wire 250ft', 'Southwire', 'ROMEX-14/2', 'Electrical', 'Wire & Cable', ['wire', 'cable', 'romex', 'electrical']),
            ('1/2" Drywall 4x8 Sheet', 'USG Sheetrock', 'DW-1/2-4X8', 'Finishes', 'Drywall', ['drywall', 'sheetrock', 'gypsum', 'finishes']),
            ('5/8" Drywall 4x8 Sheet', 'USG Sheetrock', 'DW-5/8-4X8', 'Finishes', 'Drywall', ['drywall', 'sheetrock', 'gypsum', 'finishes']),
            ('Concrete Mix 80lb Bag', 'Quikrete', 'CONC-80', 'Framing', 'Concrete', ['concrete', 'mix', 'bag', 'framing']),
            ('Sakrete Concrete Mix 60lb', 'Sakrete', 'SAK-60', 'Framing', 'Concrete', ['concrete', 'mix', 'bag', 'framing'])
        ]
        
        for name, brand, sku, trade, category, keywords in materials:
            cur.execute("""
                INSERT INTO materials (name, brand, model_sku, trade, category, keywords)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (name, brand, sku, trade, category, keywords))
        
        conn.commit()
        logger.info("✅ Materials seeded successfully")
        
        # Generate sample listings
        cur.execute("SELECT id FROM materials")
        material_ids = [row['id'] for row in cur.fetchall()]
        
        cur.execute("SELECT id, name FROM suppliers")
        suppliers_data = cur.fetchall()
        
        logger.info("🏷️  Generating sample price listings...")
        
        for material_id in material_ids:
            num_listings = random.randint(2, 4)
            selected_suppliers = random.sample(suppliers_data, min(num_listings, len(suppliers_data)))
            
            for supplier in selected_suppliers:
                base_price = random.randint(500, 15000)  # $5-$150 in cents
                has_list_price = random.random() > 0.6
                list_price = int(base_price * 1.2) if has_list_price else None
                shipping_cost = random.choice([0, 299, 450, 599])
                
                cur.execute("""
                    INSERT INTO listings (
                        material_id, supplier_id, url, base_price_cents, 
                        list_price_cents, shipping_cost_cents, 
                        availability, bulk_pricing, delivery_eta
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (material_id, supplier_id) DO NOTHING
                """, (
                    material_id, 
                    supplier['id'], 
                    f"https://{supplier['name'].lower().replace(' ', '').replace("'", '')}.com/product",
                    base_price,
                    list_price,
                    shipping_cost,
                    'in_stock' if random.random() > 0.1 else 'oos',
                    random.random() > 0.7,
                    f"{random.randint(1, 5)}-{random.randint(2, 7)} days" if shipping_cost > 0 else "Store pickup"
                ))
        
        conn.commit()
        logger.info("✅ Database seeded with sample listings")
        logger.info(f"📊 Created {len(material_ids)} materials with listings from {len(suppliers_data)} suppliers")
        
    except Exception as e:
        logger.error(f"❌ Seed error: {e}")
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

# ============================================================================
# API ENDPOINTS
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    logger.info("🚀 Starting BuildPrice API...")
    init_database()
    seed_database()
    logger.info("✅ API Server Ready")

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "BuildPrice API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health"
    }

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    db_status = "connected"
    cache_status = "connected" if redis_client else "unavailable"
    
    try:
        conn = get_db()
        conn.close()
    except:
        db_status = "disconnected"
    
    return {
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "database": db_status,
        "cache": cache_status
    }

@app.get("/api/search")
async def search_materials(q: str = Query(..., min_length=2, description="Search query")):
    """
    Search materials with flexible keyword matching
    
    - **q**: Search term (minimum 2 characters)
    - Returns: List of materials matching the search term
    """
    conn = get_db()
    cur = conn.cursor()
    
    try:
        search_term = q.lower().strip()
        logger.info(f"🔍 Searching for: {search_term}")
        
        # Flexible search using ILIKE and keyword matching
        cur.execute("""
            SELECT DISTINCT m.*
            FROM materials m
            WHERE 
                m.name ILIKE %s
                OR %s = ANY(m.keywords)
                OR m.category ILIKE %s
                OR m.brand ILIKE %s
            ORDER BY 
                CASE 
                    WHEN m.name ILIKE %s THEN 1
                    WHEN %s = ANY(m.keywords) THEN 2
                    ELSE 3
                END,
                m.name
            LIMIT 50
        """, (f'%{search_term}%', search_term, f'%{search_term}%', f'%{search_term}%', f'%{search_term}%', search_term))
        
        materials = cur.fetchall()
        
        # Convert UUID to string for JSON serialization
        for material in materials:
            material['id'] = str(material['id'])
        
        logger.info(f"✅ Found {len(materials)} materials")
        
        return {
            "query": q,
            "materials": materials,
            "count": len(materials)
        }
        
    except Exception as e:
        logger.error(f"Search error: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")
    finally:
        cur.close()
        conn.close()

@app.post("/api/listings")
async def get_listings(request: dict):
    """
    Get listings for specific materials
    
    - **material_ids**: List of material UUIDs
    - **currency**: Currency code (default: USD)
    - **min_reputation**: Minimum supplier reputation score (default: 70)
    """
    material_ids = request.get('material_ids', [])
    currency = request.get('currency', 'USD')
    min_reputation = request.get('min_reputation', 70)
    
    if not material_ids:
        raise HTTPException(status_code=400, detail="material_ids is required")
    
    conn = get_db()
    cur = conn.cursor()
    
    try:
        logger.info(f"💰 Fetching listings for {len(material_ids)} materials")
        
        cur.execute("""
            SELECT 
                l.id::text,
                l.material_id::text,
                s.name as supplier_name,
                s.reputation_score as supplier_reputation,
                m.trade,
                l.url,
                l.image_url,
                l.base_price_cents,
                l.list_price_cents,
                l.currency,
                l.unit,
                l.shipping_cost_cents,
                l.availability,
                l.delivery_eta,
                l.bulk_pricing,
                l.last_scraped_at
            FROM listings l
            JOIN suppliers s ON l.supplier_id = s.id
            JOIN materials m ON l.material_id = m.id
            WHERE 
                l.material_id = ANY(%s::uuid[])
                AND s.reputation_score >= %s
                AND s.active = true
                AND l.currency = %s
            ORDER BY (l.base_price_cents + l.shipping_cost_cents) ASC
        """, (material_ids, min_reputation, currency))
        
        rows = cur.fetchall()
        
        # Convert to response format
        listings = []
        for row in rows:
            listing = {
                "id": row['id'],
                "material_id": row['material_id'],
                "supplier_name": row['supplier_name'],
                "supplier_reputation": row['supplier_reputation'],
                "trade": row['trade'],
                "url": row['url'],
                "image_url": row['image_url'],
                "base_price": row['base_price_cents'] / 100,
                "list_price": row['list_price_cents'] / 100 if row['list_price_cents'] else None,
                "sale": row['list_price_cents'] and row['list_price_cents'] > row['base_price_cents'] * 1.05,
                "currency": row['currency'],
                "unit": row['unit'],
                "shipping_cost": row['shipping_cost_cents'] / 100,
                "availability": row['availability'],
                "delivery_eta": row['delivery_eta'],
                "bulk_pricing": row['bulk_pricing']
            }
            listings.append(listing)
        
        logger.info(f"✅ Returned {len(listings)} listings")
        
        return {
            "listings": listings,
            "count": len(listings),
            "filters": {
                "currency": currency,
                "min_reputation": min_reputation
            }
        }
        
    except Exception as e:
        logger.error(f"Listings error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch listings: {str(e)}")
    finally:
        cur.close()
        conn.close()

@app.get("/api/materials/trade/{trade_name}")
async def get_materials_by_trade(
    trade_name: str,
    limit: Optional[int] = Query(None, description="Maximum number of results")
):
    """
    Get materials by trade category
    
    - **trade_name**: Trade category (Electrical, Plumbing, etc.)
    - **limit**: Optional limit on number of results
    """
    conn = get_db()
    cur = conn.cursor()
    
    try:
        logger.info(f"📦 Fetching materials for trade: {trade_name}")
        
        query = """
            SELECT m.*, COUNT(l.id) as listing_count
            FROM materials m
            LEFT JOIN listings l ON m.id = l.material_id
            WHERE m.trade = %s
            GROUP BY m.id
            ORDER BY listing_count DESC, m.name ASC
        """
        
        params = [trade_name]
        
        if limit:
            query += " LIMIT %s"
            params.append(limit)
        
        cur.execute(query, params)
        materials = cur.fetchall()
        
        # Convert UUID to string
        for material in materials:
            material['id'] = str(material['id'])
        
        logger.info(f"✅ Found {len(materials)} materials in {trade_name} trade")
        
        return {
            "trade": trade_name,
            "materials": materials,
            "count": len(materials)
        }
        
    except Exception as e:
        logger.error(f"Trade materials error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch trade materials: {str(e)}")
    finally:
        cur.close()
        conn.close()

@app.get("/api/stats/trades")
async def get_trade_stats():
    """Get material counts by trade category"""
    conn = get_db()
    cur = conn.cursor()
    
    try:
        cur.execute("""
            SELECT trade, COUNT(*) as count
            FROM materials
            GROUP BY trade
            ORDER BY count DESC
        """)
        
        rows = cur.fetchall()
        stats = {row['trade']: row['count'] for row in rows}
        
        logger.info(f"📊 Trade stats: {stats}")
        
        return stats
        
    except Exception as e:
        logger.error(f"Trade stats error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch trade stats: {str(e)}")
    finally:
        cur.close()
        conn.close()

# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    print("""
╔════════════════════════════════════════════════╗
║     BuildPrice Backend API (Python/FastAPI)   ║
╠════════════════════════════════════════════════╣
║  Starting server...                            ║
║  Press Ctrl+C to stop                          ║
╚════════════════════════════════════════════════╝
    """)
    
    # Run server
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=3001,
        log_level="info",
        access_log=True
    )
