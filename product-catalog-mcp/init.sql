CREATE TABLE IF NOT EXISTS categories (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS products (
    id          SERIAL PRIMARY KEY,
    name        TEXT           NOT NULL,
    description TEXT           NOT NULL DEFAULT '',
    price       NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
    category    TEXT           NOT NULL REFERENCES categories(slug),
    stock_qty   INTEGER        NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    created_at  TIMESTAMPTZ    NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS products_fts_idx
    ON products USING GIN (to_tsvector('english', name || ' ' || description));

INSERT INTO categories (name, slug) VALUES
    ('Electronics',   'electronics'),
    ('Books',         'books'),
    ('Clothing',      'clothing'),
    ('Home & Garden', 'home-garden')
ON CONFLICT DO NOTHING;

-- ── Synthetic product seed data ────────────────────────────────────────────────
-- All fictional. Populated only on first container start (empty volume).
INSERT INTO products (name, description, price, category, stock_qty) VALUES
    -- Electronics
    ('Aurora Wireless Headphones',   'Over-ear Bluetooth headphones with active noise cancellation and 30-hour battery life.', 149.99, 'electronics', 120),
    ('Pulse Smartwatch S2',          'Fitness smartwatch with heart-rate monitoring, GPS, and sleep tracking.',               199.00, 'electronics',  75),
    ('Nimbus 4K Webcam',             'Ultra HD webcam with auto-focus, dual microphones, and privacy shutter.',                 89.50, 'electronics', 200),
    ('VoltEdge USB-C Charger 65W',   'Compact gallium-nitride charger with three ports for laptops and phones.',                39.99, 'electronics', 340),
    ('EchoBeam Bluetooth Speaker',   'Portable waterproof speaker with 360-degree sound and 12-hour playtime.',                 59.95, 'electronics', 160),
    ('Quartz Mechanical Keyboard',   'Hot-swappable mechanical keyboard with RGB backlight and tactile brown switches.',       119.00, 'electronics',  95),
    -- Books
    ('The Silent Cartographer',      'A sweeping fantasy novel about a mapmaker who discovers lands that should not exist.',     18.99, 'books',       210),
    ('Foundations of Async Systems', 'A practical engineering guide to building resilient distributed applications.',           44.00, 'books',        60),
    ('Gardens of the Mind',          'A meditative essay collection on creativity, focus, and slow thinking.',                  15.50, 'books',       130),
    ('Recipes from a Small Kitchen', 'Ninety weeknight recipes designed for tiny apartments and shorter attention spans.',      27.95, 'books',        85),
    ('Quantum for the Curious',      'An approachable introduction to quantum mechanics with no heavy math required.',          22.00, 'books',       140),
    -- Clothing
    ('Trailhead Merino Hoodie',      'Midweight merino-blend hoodie for hiking and everyday layering.',                         98.00, 'clothing',     70),
    ('Harbor Rain Jacket',           'Fully seam-sealed waterproof shell with packable hood.',                                 134.99, 'clothing',     45),
    ('Everyday Cotton Tee (3-pack)', 'Soft organic-cotton crew-neck t-shirts in assorted neutral colors.',                      32.00, 'clothing',    300),
    ('Summit Wool Socks',            'Cushioned crew socks with reinforced heel and moisture-wicking fibers.',                  16.50, 'clothing',    250),
    ('Drift Canvas Sneakers',        'Low-profile canvas sneakers with cork footbed and rubber outsole.',                       64.00, 'clothing',    110),
    -- Home & Garden
    ('Terra Ceramic Planter Set',    'Set of three glazed stoneware planters with bamboo drip trays.',                          42.00, 'home-garden', 180),
    ('Lumen Desk Lamp',              'Dimmable LED desk lamp with adjustable color temperature and USB port.',                  54.99, 'home-garden',  90),
    ('Grove Cast-Iron Skillet 12"',  'Pre-seasoned cast-iron skillet suitable for stovetop, oven, and campfire.',              49.95, 'home-garden', 130),
    ('Meadow Cotton Throw Blanket',  'Chunky knit throw in soft recycled cotton, machine washable.',                           38.00, 'home-garden', 160),
    ('Fern Self-Watering Pot',       'Self-watering indoor planter with water-level indicator for thirsty houseplants.',        24.50, 'home-garden', 220),
    ('Orchard Pruning Shears',       'Bypass pruning shears with titanium-coated blades and ergonomic grip.',                   29.99, 'home-garden', 140)
ON CONFLICT DO NOTHING;
