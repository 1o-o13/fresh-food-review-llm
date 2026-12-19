-- AI가 낸 결과(classifications, actions)는 고치지 않는다. 사람이 고친 값은 corrections에 쌓고, 읽을 때 review_current가 덧씌운다.
CREATE TABLE IF NOT EXISTS batches (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reviews (
    id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id integer NOT NULL REFERENCES batches,
    code     text NOT NULL,                              -- 파일에 적힌 리뷰 ID (W001 등)
    rating   smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
    body     text NOT NULL,
    UNIQUE (batch_id, code)
);

CREATE TABLE IF NOT EXISTS classifications (
    review_id      integer PRIMARY KEY REFERENCES reviews,
    prompt_version text NOT NULL,
    is_food        text NOT NULL CHECK (is_food IN ('Y', 'N')),
    category       text NOT NULL,
    has_complaint  text NOT NULL CHECK (has_complaint IN ('Y', 'N')),
    main           text NOT NULL,
    sub            text NOT NULL,
    reason         text NOT NULL
);

CREATE TABLE IF NOT EXISTS actions (
    review_id integer PRIMARY KEY REFERENCES reviews,
    action    text NOT NULL,
    gave_up   text NOT NULL CHECK (gave_up IN ('Y', 'N')),
    reason    text NOT NULL
);

CREATE TABLE IF NOT EXISTS corrections (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    review_id  integer NOT NULL REFERENCES reviews,
    field      text NOT NULL CHECK (field IN ('is_food', 'category', 'has_complaint', 'main', 'sub', 'action', 'gave_up')),
    before     text,                                     -- 조치가 정해지지 않았던 리뷰는 NULL
    after      text NOT NULL,
    reason     text NOT NULL,
    source     text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS corrections_review_id ON corrections (review_id);

-- 사람이 보고 AI 결과가 맞다고 확인한 리뷰
CREATE TABLE IF NOT EXISTS approvals (
    review_id  integer PRIMARY KEY REFERENCES reviews,
    source     text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- 수정이 반영된 지금 값. 같은 칸을 여러 번 고쳤으면 마지막 값이 남는다.
CREATE OR REPLACE VIEW review_current AS
SELECT v.*,
       CASE WHEN v.is_food = 'Y' AND v.has_complaint = 'Y' THEN COALESCE(v.fix ->> 'action', a.action) END   AS action,
       CASE WHEN v.is_food = 'Y' AND v.has_complaint = 'Y' THEN COALESCE(v.fix ->> 'gave_up', a.gave_up) END AS gave_up,
       CASE WHEN v.fix IS NOT NULL THEN '수정' WHEN p.review_id IS NOT NULL THEN '승인' ELSE '미검토' END    AS status
FROM (
    SELECT r.id, b.name AS batch, r.code, r.rating, r.body, f.fix,
           COALESCE(f.fix ->> 'is_food', c.is_food)             AS is_food,
           COALESCE(f.fix ->> 'category', c.category)           AS category,
           COALESCE(f.fix ->> 'has_complaint', c.has_complaint) AS has_complaint,
           COALESCE(f.fix ->> 'main', c.main)                   AS main,
           COALESCE(f.fix ->> 'sub', c.sub)                     AS sub
    FROM reviews r
    JOIN batches b ON b.id = r.batch_id
    JOIN classifications c ON c.review_id = r.id
    CROSS JOIN LATERAL (SELECT jsonb_object_agg(k.field, k.after ORDER BY k.id) AS fix
                        FROM corrections k WHERE k.review_id = r.id) f
) v
LEFT JOIN actions a ON a.review_id = v.id
LEFT JOIN approvals p ON p.review_id = v.id;
