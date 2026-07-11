-- ============================================================================
-- Recruit demo seed data
--
-- Populates every table with realistic, cross-referenced rows so the app is
-- demoable immediately after migrations are applied. All seeded users share
-- the password: Password123!
--
-- Run after every migration in supabase/migrations/ has been applied.
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- Auth users + profiles
--
-- We insert into auth.users and public.profiles directly (rather than
-- relying purely on the handle_new_user trigger) so profiles can be fully
-- populated -- including subscription_status/trial_ends_at, which a normal
-- UPDATE could not touch once profiles_protect_privileged_columns is active
-- outside of a platform-admin session. The on_auth_user_created trigger is
-- disabled for the duration of this block to avoid a duplicate-insert
-- conflict on public.profiles.id.
-- ----------------------------------------------------------------------------
set session_replication_role = replica;

insert into auth.users (
  instance_id, id, aud, role, email, encrypted_password,
  email_confirmed_at, created_at, updated_at,
  raw_app_meta_data, raw_user_meta_data, is_super_admin,
  confirmation_token, recovery_token, email_change_token_new, email_change
)
values
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000001', 'authenticated', 'authenticated', 'alice@example.com', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"candidate","full_name":"Alice Chen"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000002', 'authenticated', 'authenticated', 'brian@example.com', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"candidate","full_name":"Brian Osei"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000003', 'authenticated', 'authenticated', 'carla@example.com', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"candidate","full_name":"Carla Mendes"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000004', 'authenticated', 'authenticated', 'david@example.com', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"candidate","full_name":"David Kim"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000005', 'authenticated', 'authenticated', 'elena@example.com', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"candidate","full_name":"Elena Petrova"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000006', 'authenticated', 'authenticated', 'farouk@example.com', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"candidate","full_name":"Farouk Ahmed"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000007', 'authenticated', 'authenticated', 'grace@nimbuscloud.io', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"employer","full_name":"Grace Lin"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000008', 'authenticated', 'authenticated', 'hassan@brightpath.io', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"employer","full_name":"Hassan Ali"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000009', 'authenticated', 'authenticated', 'isabel@vertexrobotics.io', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"employer","full_name":"Isabel Rocha"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000010', 'authenticated', 'authenticated', 'jack@nimbuscloud.io', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"employer","full_name":"Jack Nguyen"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000011', 'authenticated', 'authenticated', 'karen@stanford.edu', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"school_admin","full_name":"Karen Wu"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000012', 'authenticated', 'authenticated', 'priya@recruit.app', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"platform_admin","full_name":"Priya Sharma"}', false, '', '', '', ''),
  ('00000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000013', 'authenticated', 'authenticated', 'system@recruit.app', crypt('Password123!', gen_salt('bf')), now(), now(), now(), '{"provider":"email","providers":["email"]}', '{"role":"platform_admin","full_name":"Recruit System"}', false, '', '', '', '');

insert into public.profiles (id, email, role, full_name, headline, bio, location, account_status, subscription_status, trial_ends_at)
values
  ('20000000-0000-0000-0000-000000000001', 'alice@example.com', 'candidate', 'Alice Chen', 'CS Senior @ Stanford | Backend & Distributed Systems', 'Building scalable systems and looking for a full-time backend role after graduation.', 'Palo Alto, CA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000002', 'brian@example.com', 'candidate', 'Brian Osei', 'SRE Intern | Cloud Infrastructure Enthusiast', 'Berkeley EECS junior interested in reliability engineering.', 'Berkeley, CA', 'active', 'trial', now() + interval '14 days'),
  ('20000000-0000-0000-0000-000000000003', 'carla@example.com', 'candidate', 'Carla Mendes', 'ML Research @ Stanford', 'Working on applied ML for healthcare, seeking research-adjacent internships.', 'Stanford, CA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000004', 'david@example.com', 'candidate', 'David Kim', 'Robotics @ Georgia Tech', 'Robotics and firmware, previously interned at a drone startup.', 'Atlanta, GA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000005', 'elena@example.com', 'candidate', 'Elena Petrova', 'Data Analyst | SQL, Python, dashboards', 'Recent grad open to data analyst and BI roles.', 'San Francisco, CA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000006', 'farouk@example.com', 'candidate', 'Farouk Ahmed', 'Firmware Engineer | Embedded Systems', 'Berkeley grad focused on embedded C and RTOS.', 'Oakland, CA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000007', 'grace@nimbuscloud.io', 'employer', 'Grace Lin', 'Head of Talent @ Nimbus Cloud', 'Hiring across platform engineering at Nimbus Cloud.', 'San Francisco, CA', 'active', 'active', null),
  ('20000000-0000-0000-0000-000000000008', 'hassan@brightpath.io', 'employer', 'Hassan Ali', 'Founder @ BrightPath Analytics', 'Building the analytics layer for modern sales teams.', 'New York, NY', 'active', 'trial', now() + interval '30 days'),
  ('20000000-0000-0000-0000-000000000009', 'isabel@vertexrobotics.io', 'employer', 'Isabel Rocha', 'VP Engineering @ Vertex Robotics', 'Leading the robotics software team at Vertex.', 'Pittsburgh, PA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000010', 'jack@nimbuscloud.io', 'employer', 'Jack Nguyen', 'Technical Recruiter @ Nimbus Cloud', 'Sourcing backend and SRE talent.', 'San Francisco, CA', 'active', 'active', null),
  ('20000000-0000-0000-0000-000000000011', 'karen@stanford.edu', 'school_admin', 'Karen Wu', 'Career Services @ Stanford University', 'Managing employer partnerships for Stanford students.', 'Stanford, CA', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000012', 'priya@recruit.app', 'platform_admin', 'Priya Sharma', 'Trust & Safety @ Recruit', 'Keeping the platform healthy.', 'Remote', 'active', 'free', null),
  ('20000000-0000-0000-0000-000000000013', 'system@recruit.app', 'platform_admin', 'Recruit System', 'Automated moderation actor', 'System account for automated moderation actions. Not a human.', 'Cloud', 'active', 'free', null);

set session_replication_role = default;

-- Replica mode above also skipped the profiles search_vector trigger; this
-- no-op update re-fires it so seeded people are findable via full-text search.
update public.profiles set full_name = full_name;

-- ----------------------------------------------------------------------------
-- Schools
-- ----------------------------------------------------------------------------
insert into public.schools (id, name, domain, verified)
values
  ('10000000-0000-0000-0000-000000000001', 'Stanford University', 'stanford.edu', true),
  ('10000000-0000-0000-0000-000000000002', 'UC Berkeley', 'berkeley.edu', true),
  ('10000000-0000-0000-0000-000000000003', 'Georgia Institute of Technology', 'gatech.edu', true);

insert into public.school_admins (school_id, profile_id)
values ('10000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000011');

-- ----------------------------------------------------------------------------
-- Candidate profiles, skills, education, school affiliations
-- ----------------------------------------------------------------------------
insert into public.candidate_profiles (id, resume_url, portfolio_urls, open_to_work)
values
  ('20000000-0000-0000-0000-000000000001', 'resumes/20000000-0000-0000-0000-000000000001/alice-chen-resume.pdf', array['https://alicechen.dev'], true),
  ('20000000-0000-0000-0000-000000000002', 'resumes/20000000-0000-0000-0000-000000000002/brian-osei-resume.pdf', array['https://github.com/briano'], true),
  ('20000000-0000-0000-0000-000000000003', 'resumes/20000000-0000-0000-0000-000000000003/carla-mendes-resume.pdf', array['https://carlamendes.ai'], true),
  ('20000000-0000-0000-0000-000000000004', 'resumes/20000000-0000-0000-0000-000000000004/david-kim-resume.pdf', array['https://github.com/dkim-robotics'], false),
  ('20000000-0000-0000-0000-000000000005', 'resumes/20000000-0000-0000-0000-000000000005/elena-petrova-resume.pdf', array[]::text[], true),
  ('20000000-0000-0000-0000-000000000006', 'resumes/20000000-0000-0000-0000-000000000006/farouk-ahmed-resume.pdf', array['https://github.com/farouk-embedded'], true);

insert into public.skills (id, name)
values
  ('50000000-0000-0000-0000-000000000001', 'JavaScript'),
  ('50000000-0000-0000-0000-000000000002', 'Python'),
  ('50000000-0000-0000-0000-000000000003', 'SQL'),
  ('50000000-0000-0000-0000-000000000004', 'React'),
  ('50000000-0000-0000-0000-000000000005', 'Machine Learning'),
  ('50000000-0000-0000-0000-000000000006', 'Robotics'),
  ('50000000-0000-0000-0000-000000000007', 'Data Analysis'),
  ('50000000-0000-0000-0000-000000000008', 'Product Design'),
  ('50000000-0000-0000-0000-000000000009', 'Go'),
  ('50000000-0000-0000-0000-000000000010', 'Kubernetes');

insert into public.candidate_skills (candidate_id, skill_id, proficiency)
values
  ('20000000-0000-0000-0000-000000000001', '50000000-0000-0000-0000-000000000002', 'advanced'),
  ('20000000-0000-0000-0000-000000000001', '50000000-0000-0000-0000-000000000003', 'advanced'),
  ('20000000-0000-0000-0000-000000000001', '50000000-0000-0000-0000-000000000009', 'intermediate'),
  ('20000000-0000-0000-0000-000000000002', '50000000-0000-0000-0000-000000000010', 'intermediate'),
  ('20000000-0000-0000-0000-000000000002', '50000000-0000-0000-0000-000000000002', 'intermediate'),
  ('20000000-0000-0000-0000-000000000003', '50000000-0000-0000-0000-000000000005', 'advanced'),
  ('20000000-0000-0000-0000-000000000003', '50000000-0000-0000-0000-000000000002', 'advanced'),
  ('20000000-0000-0000-0000-000000000004', '50000000-0000-0000-0000-000000000006', 'advanced'),
  ('20000000-0000-0000-0000-000000000005', '50000000-0000-0000-0000-000000000007', 'advanced'),
  ('20000000-0000-0000-0000-000000000005', '50000000-0000-0000-0000-000000000003', 'intermediate'),
  ('20000000-0000-0000-0000-000000000006', '50000000-0000-0000-0000-000000000006', 'intermediate'),
  ('20000000-0000-0000-0000-000000000006', '50000000-0000-0000-0000-000000000009', 'beginner');

insert into public.education_history (candidate_id, school_id, school_name, degree, field_of_study, start_date, end_date, is_current)
values
  ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000001', null, 'B.S.', 'Computer Science', '2022-09-01', null, true),
  ('20000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000002', null, 'B.S.', 'EECS', '2023-09-01', null, true),
  ('20000000-0000-0000-0000-000000000003', '10000000-0000-0000-0000-000000000001', null, 'M.S.', 'Computer Science', '2024-09-01', null, true),
  ('20000000-0000-0000-0000-000000000004', '10000000-0000-0000-0000-000000000003', null, 'B.S.', 'Mechanical Engineering', '2021-08-01', '2025-05-01', false),
  ('20000000-0000-0000-0000-000000000005', null, 'University of Michigan', 'B.A.', 'Statistics', '2020-09-01', '2024-05-01', false),
  ('20000000-0000-0000-0000-000000000006', '10000000-0000-0000-0000-000000000002', null, 'B.S.', 'Electrical Engineering', '2020-09-01', '2024-05-01', false);

insert into public.candidate_school_affiliations (candidate_id, school_id, verified)
values
  ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000001', true),
  ('20000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000002', true),
  ('20000000-0000-0000-0000-000000000003', '10000000-0000-0000-0000-000000000001', true),
  ('20000000-0000-0000-0000-000000000004', '10000000-0000-0000-0000-000000000003', false),
  ('20000000-0000-0000-0000-000000000006', '10000000-0000-0000-0000-000000000002', true);

-- ----------------------------------------------------------------------------
-- Companies + members
-- ----------------------------------------------------------------------------
insert into public.companies (id, name, slug, description, website, industry, size, verification_status, verified_at, subscription_status, trial_ends_at, created_by)
values
  ('30000000-0000-0000-0000-000000000001', 'Nimbus Cloud', 'nimbus-cloud', 'Managed cloud infrastructure for growing engineering teams.', 'https://nimbuscloud.io', 'Cloud Infrastructure', '201-500', 'verified', now() - interval '90 days', 'active', null, '20000000-0000-0000-0000-000000000007'),
  ('30000000-0000-0000-0000-000000000002', 'BrightPath Analytics', 'brightpath-analytics', 'Sales analytics and forecasting for B2B revenue teams.', 'https://brightpath.io', 'Software', '11-50', 'verified', now() - interval '30 days', 'trial', now() + interval '30 days', '20000000-0000-0000-0000-000000000008'),
  ('30000000-0000-0000-0000-000000000003', 'Vertex Robotics', 'vertex-robotics', 'Autonomous mobile robots for warehouse logistics.', 'https://vertexrobotics.io', 'Robotics', '51-200', 'pending', null, 'free', null, '20000000-0000-0000-0000-000000000009');

-- Owners are auto-enrolled by the on_company_created trigger; add the
-- second Nimbus Cloud teammate explicitly.
insert into public.company_members (company_id, profile_id, role)
values ('30000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000010', 'recruiter');

-- ----------------------------------------------------------------------------
-- Jobs, school targeting, application questions
-- ----------------------------------------------------------------------------
insert into public.jobs (id, company_id, title, description, location, employment_type, pay_min, pay_max, pay_currency, status, visibility, application_deadline, is_featured, created_by, created_at)
values
  ('40000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000001', 'Backend Engineer, Platform', 'Design and build the core APIs powering Nimbus Cloud''s provisioning platform. Go, Postgres, Kubernetes.', 'San Francisco, CA (Hybrid)', 'full_time', 140000, 190000, 'USD', 'open', 'public', now() + interval '45 days', true, '20000000-0000-0000-0000-000000000007', now() - interval '10 days'),
  ('40000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000001', 'Site Reliability Intern', 'Summer internship on the SRE team working on observability and on-call tooling.', 'San Francisco, CA', 'internship', 45, 55, 'USD', 'open', 'public', now() + interval '20 days', true, '20000000-0000-0000-0000-000000000010', now() - interval '5 days'),
  ('40000000-0000-0000-0000-000000000003', '30000000-0000-0000-0000-000000000001', 'Senior Product Designer', 'Own end-to-end design for the developer console.', 'Remote (US)', 'full_time', 150000, 200000, 'USD', 'draft', 'public', null, false, '20000000-0000-0000-0000-000000000007', now() - interval '2 days'),
  ('40000000-0000-0000-0000-000000000004', '30000000-0000-0000-0000-000000000002', 'Data Analyst', 'Build dashboards and forecasting models for our customer success team.', 'New York, NY', 'full_time', 95000, 120000, 'USD', 'open', 'public', now() + interval '30 days', false, '20000000-0000-0000-0000-000000000008', now() - interval '15 days'),
  ('40000000-0000-0000-0000-000000000005', '30000000-0000-0000-0000-000000000002', 'ML Research Intern', 'Work with the founding team on churn-prediction models. Open to Stanford and Berkeley students.', 'New York, NY (Remote OK)', 'internship', 40, 50, 'USD', 'open', 'school_targeted', now() + interval '25 days', false, '20000000-0000-0000-0000-000000000008', now() - interval '8 days'),
  ('40000000-0000-0000-0000-000000000006', '30000000-0000-0000-0000-000000000003', 'Robotics Software Engineer', 'Develop navigation and fleet-coordination software for autonomous mobile robots.', 'Pittsburgh, PA', 'full_time', 130000, 170000, 'USD', 'open', 'public', now() + interval '40 days', false, '20000000-0000-0000-0000-000000000009', now() - interval '20 days'),
  ('40000000-0000-0000-0000-000000000007', '30000000-0000-0000-0000-000000000003', 'Mechanical Engineering Co-op', 'Co-op supporting mechanical design of next-gen robot chassis.', 'Pittsburgh, PA', 'internship', 35, 42, 'USD', 'closed', 'public', now() - interval '5 days', false, '20000000-0000-0000-0000-000000000009', now() - interval '60 days'),
  ('40000000-0000-0000-0000-000000000008', '30000000-0000-0000-0000-000000000003', 'Firmware Engineer', 'Own the embedded firmware stack for our sensor modules.', 'Pittsburgh, PA (Remote OK)', 'contract', 90, 120, 'USD', 'open', 'public', now() + interval '35 days', false, '20000000-0000-0000-0000-000000000009', now() - interval '3 days');

insert into public.job_school_targets (job_id, school_id)
values
  ('40000000-0000-0000-0000-000000000005', '10000000-0000-0000-0000-000000000001'),
  ('40000000-0000-0000-0000-000000000005', '10000000-0000-0000-0000-000000000002');

insert into public.job_questions (id, job_id, question_text, question_type, is_required, sort_order)
values
  ('90000000-0000-0000-0000-000000000001', '40000000-0000-0000-0000-000000000001', 'Why are you interested in Nimbus Cloud?', 'long_text', true, 1),
  ('90000000-0000-0000-0000-000000000002', '40000000-0000-0000-0000-000000000001', 'Are you authorized to work in the US?', 'yes_no', true, 2),
  ('90000000-0000-0000-0000-000000000003', '40000000-0000-0000-0000-000000000005', 'What relevant coursework or research have you done?', 'long_text', true, 1);

-- ----------------------------------------------------------------------------
-- Applications, answers, saved jobs
-- (applicant_count on jobs is maintained automatically by trigger)
-- ----------------------------------------------------------------------------
insert into public.applications (id, job_id, candidate_id, status, resume_url_snapshot, cover_note, applied_at, status_updated_at)
values
  ('a0000000-0000-0000-0000-000000000001', '40000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', 'applied', 'resumes/20000000-0000-0000-0000-000000000001/alice-chen-resume.pdf', 'Excited about the platform team''s work on multi-region provisioning.', now() - interval '9 days', now() - interval '9 days'),
  ('a0000000-0000-0000-0000-000000000002', '40000000-0000-0000-0000-000000000004', '20000000-0000-0000-0000-000000000001', 'interviewing', 'resumes/20000000-0000-0000-0000-000000000001/alice-chen-resume.pdf', 'I have a strong SQL background from coursework and TA work.', now() - interval '13 days', now() - interval '2 days'),
  ('a0000000-0000-0000-0000-000000000003', '40000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000002', 'under_review', 'resumes/20000000-0000-0000-0000-000000000002/brian-osei-resume.pdf', 'I run Berkeley''s SRE club and love on-call tooling.', now() - interval '4 days', now() - interval '1 day'),
  ('a0000000-0000-0000-0000-000000000004', '40000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000003', 'applied', 'resumes/20000000-0000-0000-0000-000000000003/carla-mendes-resume.pdf', 'My thesis work is directly applicable to churn modeling.', now() - interval '6 days', now() - interval '6 days'),
  ('a0000000-0000-0000-0000-000000000005', '40000000-0000-0000-0000-000000000006', '20000000-0000-0000-0000-000000000004', 'offer', 'resumes/20000000-0000-0000-0000-000000000004/david-kim-resume.pdf', 'Previously shipped navigation stacks for a drone startup.', now() - interval '18 days', now() - interval '1 day'),
  ('a0000000-0000-0000-0000-000000000006', '40000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000005', 'rejected', 'resumes/20000000-0000-0000-0000-000000000005/elena-petrova-resume.pdf', 'Looking to transition from data analytics into backend engineering.', now() - interval '9 days', now() - interval '3 days'),
  ('a0000000-0000-0000-0000-000000000007', '40000000-0000-0000-0000-000000000008', '20000000-0000-0000-0000-000000000006', 'applied', 'resumes/20000000-0000-0000-0000-000000000006/farouk-ahmed-resume.pdf', 'Embedded C is my specialty, happy to share past firmware projects.', now() - interval '2 days', now() - interval '2 days');

insert into public.application_answers (application_id, job_question_id, answer_text)
values
  ('a0000000-0000-0000-0000-000000000001', '90000000-0000-0000-0000-000000000001', 'I want to work on infrastructure that developers rely on every day, and Nimbus''s multi-region story is exactly that.'),
  ('a0000000-0000-0000-0000-000000000001', '90000000-0000-0000-0000-000000000002', 'Yes'),
  ('a0000000-0000-0000-0000-000000000004', '90000000-0000-0000-0000-000000000003', 'My thesis applies gradient-boosted trees to customer churn prediction using time-series features.');

insert into public.saved_jobs (candidate_id, job_id)
values
  ('20000000-0000-0000-0000-000000000002', '40000000-0000-0000-0000-000000000001'),
  ('20000000-0000-0000-0000-000000000002', '40000000-0000-0000-0000-000000000006'),
  ('20000000-0000-0000-0000-000000000005', '40000000-0000-0000-0000-000000000004');

-- ----------------------------------------------------------------------------
-- Posts, likes, comments
-- (like_count/comment_count on posts are maintained automatically by trigger)
-- ----------------------------------------------------------------------------
insert into public.posts (id, author_profile_id, company_id, content, visibility, created_at)
values
  ('60000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000007', '30000000-0000-0000-0000-000000000001', 'We''re hiring backend engineers and SREs at Nimbus Cloud! Check out our open roles.', 'public', now() - interval '9 days'),
  ('60000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000001', null, 'Just wrapped up a great internship interview loop. Prepping for platform engineering interviews is no joke!', 'public', now() - interval '7 days'),
  ('60000000-0000-0000-0000-000000000003', '20000000-0000-0000-0000-000000000008', '30000000-0000-0000-0000-000000000002', 'Thrilled to share BrightPath Analytics closed our seed round. Hiring our first data team!', 'public', now() - interval '20 days'),
  ('60000000-0000-0000-0000-000000000004', '20000000-0000-0000-0000-000000000004', null, 'Shipped a new path-planning demo for my capstone project. Video coming soon.', 'public', now() - interval '4 days'),
  ('60000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000002', null, 'Anyone have advice on breaking into SRE roles as a new grad? Would love to chat.', 'connections', now() - interval '3 days'),
  ('60000000-0000-0000-0000-000000000006', '20000000-0000-0000-0000-000000000009', '30000000-0000-0000-0000-000000000003', 'Join us next week for a virtual tech talk on autonomous fleet coordination.', 'public', now() - interval '6 days'),
  ('60000000-0000-0000-0000-000000000007', '20000000-0000-0000-0000-000000000005', null, 'Excited to start applying for data analyst roles this summer.', 'public', now() - interval '2 days'),
  ('60000000-0000-0000-0000-000000000008', '20000000-0000-0000-0000-000000000006', null, 'Check out this free RTOS overview I put together for embedded newcomers.', 'public', now() - interval '1 day');

insert into public.post_likes (post_id, profile_id)
values
  ('60000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001'),
  ('60000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000002'),
  ('60000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000007'),
  ('60000000-0000-0000-0000-000000000003', '20000000-0000-0000-0000-000000000003'),
  ('60000000-0000-0000-0000-000000000008', '20000000-0000-0000-0000-000000000004');

insert into public.post_comments (post_id, author_profile_id, content)
values
  ('60000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', 'Just applied to the Backend Engineer role!'),
  ('60000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000010', 'Good luck, Alice!'),
  ('60000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000006', 'Happy to share what worked for me, let''s connect.');

-- ----------------------------------------------------------------------------
-- Connections, company follows
-- ----------------------------------------------------------------------------
insert into public.connections (requester_id, addressee_id, status, responded_at)
values
  ('20000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000002', 'accepted', now() - interval '5 days'),
  ('20000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000007', 'accepted', now() - interval '4 days'),
  ('20000000-0000-0000-0000-000000000003', '20000000-0000-0000-0000-000000000004', 'pending', null),
  ('20000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000006', 'accepted', now() - interval '2 days');

insert into public.company_follows (profile_id, company_id)
values
  ('20000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000001'),
  ('20000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000003'),
  ('20000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000002'),
  ('20000000-0000-0000-0000-000000000005', '30000000-0000-0000-0000-000000000001');

-- ----------------------------------------------------------------------------
-- Conversations + messages
-- (last_message_at on conversations is maintained automatically by trigger)
-- ----------------------------------------------------------------------------
insert into public.conversations (id, is_group, created_at)
values
  ('70000000-0000-0000-0000-000000000001', false, now() - interval '4 days'),
  ('70000000-0000-0000-0000-000000000002', false, now() - interval '2 days');

insert into public.conversation_participants (conversation_id, profile_id, last_read_at)
values
  ('70000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000007', now() - interval '3 days'),
  ('70000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', now() - interval '3 days'),
  ('70000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000008', null),
  ('70000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000002', null);

insert into public.messages (conversation_id, sender_id, content, sent_at, read_at)
values
  ('70000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000007', 'Hi Alice, loved your application for the Backend Engineer role. Do you have time this week for a quick call?', now() - interval '4 days', now() - interval '3 days'),
  ('70000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', 'Hi Grace, yes! I''m free Thursday afternoon.', now() - interval '3 days' - interval '2 hours', now() - interval '3 days'),
  ('70000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000008', 'Hi Brian, thanks for saving our Data Analyst posting -- happy to answer questions about the role.', now() - interval '2 days', null);

-- ----------------------------------------------------------------------------
-- Events + RSVPs
-- ----------------------------------------------------------------------------
insert into public.events (id, company_id, school_id, title, description, event_type, start_time, end_time, location_or_link, created_by)
values
  ('80000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000001', null, 'Nimbus Cloud Tech Talk: Multi-Region Provisioning', 'A deep dive into how we provision infrastructure across regions.', 'virtual', now() + interval '7 days', now() + interval '7 days' + interval '1 hour', 'https://meet.recruit.app/nimbus-tech-talk', '20000000-0000-0000-0000-000000000007'),
  ('80000000-0000-0000-0000-000000000002', null, '10000000-0000-0000-0000-000000000001', 'Stanford Spring Career Fair', 'Meet employers hiring Stanford students and alumni.', 'in_person', now() + interval '14 days', now() + interval '14 days' + interval '4 hours', 'Stanford Career Center, Palo Alto, CA', '20000000-0000-0000-0000-000000000011');

insert into public.event_rsvps (event_id, profile_id, rsvp_status)
values
  ('80000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', 'going'),
  ('80000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000002', 'interested'),
  ('80000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000003', 'going'),
  ('80000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000001', 'interested');

-- ----------------------------------------------------------------------------
-- Trust & safety
-- ----------------------------------------------------------------------------
insert into public.reports (reporter_id, target_type, target_id, reason, details, status)
values
  ('20000000-0000-0000-0000-000000000005', 'post', '60000000-0000-0000-0000-000000000007', 'spam', 'Reported by mistake while testing the report flow.', 'dismissed');

update public.posts set visibility_status = 'limited_reach' where id = '60000000-0000-0000-0000-000000000004';

insert into public.moderation_actions (target_type, target_id, action, admin_id, notes)
values
  ('post', '60000000-0000-0000-0000-000000000004', 'limited_reach', '20000000-0000-0000-0000-000000000012', 'Auto-limited pending review of external link; no policy violation found yet.');

-- ----------------------------------------------------------------------------
-- Notifications
-- ----------------------------------------------------------------------------
insert into public.notifications (profile_id, type, payload, read_at)
values
  ('20000000-0000-0000-0000-000000000001', 'message_received', '{"conversation_id":"70000000-0000-0000-0000-000000000001"}', now() - interval '3 days'),
  ('20000000-0000-0000-0000-000000000001', 'application_status_changed', '{"application_id":"a0000000-0000-0000-0000-000000000002","status":"interviewing"}', null),
  ('20000000-0000-0000-0000-000000000007', 'new_application', '{"application_id":"a0000000-0000-0000-0000-000000000001","job_id":"40000000-0000-0000-0000-000000000001"}', null);

-- ----------------------------------------------------------------------------
-- Recommendation-supporting data
-- ----------------------------------------------------------------------------
insert into public.candidate_preferences (candidate_id, desired_roles, desired_locations, min_salary, max_salary, industries, employment_types, remote_ok)
values
  ('20000000-0000-0000-0000-000000000001', array['Backend Engineer','Platform Engineer'], array['San Francisco, CA','Remote'], 130000, 190000, array['Cloud Infrastructure','Software'], array['full_time'], true),
  ('20000000-0000-0000-0000-000000000002', array['Site Reliability Engineer'], array['San Francisco, CA','Berkeley, CA'], 40, 60, array['Cloud Infrastructure'], array['internship'], false),
  ('20000000-0000-0000-0000-000000000003', array['ML Research Intern','Data Scientist'], array['New York, NY','Remote'], 40, 60, array['Software'], array['internship'], true);

insert into public.job_recommendations (candidate_id, job_id, score, surfaced_at)
values
  ('20000000-0000-0000-0000-000000000001', '40000000-0000-0000-0000-000000000004', 0.9200, now() - interval '1 day'),
  ('20000000-0000-0000-0000-000000000001', '40000000-0000-0000-0000-000000000006', 0.8100, now() - interval '1 day'),
  ('20000000-0000-0000-0000-000000000002', '40000000-0000-0000-0000-000000000001', 0.7500, null);

-- ----------------------------------------------------------------------------
-- Feature usage (free-tier limit tracking)
-- ----------------------------------------------------------------------------
insert into public.feature_usage (company_id, feature_key, count, period_start)
values
  ('30000000-0000-0000-0000-000000000001', 'active_job_postings', 3, date_trunc('month', now())::date),
  ('30000000-0000-0000-0000-000000000003', 'active_job_postings', 2, date_trunc('month', now())::date);

insert into public.feature_usage (profile_id, feature_key, count, period_start)
values
  ('20000000-0000-0000-0000-000000000001', 'applications_this_month', 2, date_trunc('month', now())::date),
  ('20000000-0000-0000-0000-000000000002', 'applications_this_month', 1, date_trunc('month', now())::date);

-- ----------------------------------------------------------------------------
-- App-layer demo data (migration 0015 tables + enriched job fields)
-- ----------------------------------------------------------------------------
update public.jobs set work_mode = 'remote'
  where id in ('40000000-0000-0000-0000-000000000003', '40000000-0000-0000-0000-000000000008');
update public.jobs set work_mode = 'hybrid'
  where id in ('40000000-0000-0000-0000-000000000001', '40000000-0000-0000-0000-000000000005');
update public.jobs set qualifications = '3+ years with Go or a systems language; production Postgres experience; Kubernetes familiarity a plus.'
  where id = '40000000-0000-0000-0000-000000000001';
update public.jobs set qualifications = 'Strong SQL; experience building dashboards (Looker/Tableau/Metabase); statistics coursework.'
  where id = '40000000-0000-0000-0000-000000000004';
update public.jobs set qualifications = 'Embedded C/C++, RTOS experience, comfort reading schematics.'
  where id = '40000000-0000-0000-0000-000000000008';

insert into public.work_experiences (candidate_id, company_name, title, location, start_date, end_date, is_current, description)
values
  ('20000000-0000-0000-0000-000000000001', 'Streamline Data', 'Backend Engineering Intern', 'San Francisco, CA', '2025-06-01', '2025-09-01', false, 'Built a Kafka-backed event ingestion pipeline handling 50k events/min.'),
  ('20000000-0000-0000-0000-000000000001', 'Stanford CS Dept', 'Teaching Assistant, CS161', 'Stanford, CA', '2025-09-15', null, true, 'TA for algorithms; run sections of 40 students.'),
  ('20000000-0000-0000-0000-000000000002', 'Berkeley SRE Club', 'President', 'Berkeley, CA', '2025-01-01', null, true, 'Organize on-call simulation workshops and infra talks.'),
  ('20000000-0000-0000-0000-000000000004', 'SkyLift Drones', 'Robotics Intern', 'Atlanta, GA', '2024-05-01', '2024-08-15', false, 'Shipped waypoint navigation for a delivery drone prototype.'),
  ('20000000-0000-0000-0000-000000000005', 'Michigan Analytics Lab', 'Research Assistant', 'Ann Arbor, MI', '2023-09-01', '2024-05-01', false, 'Cleaned and modeled longitudinal survey data in Python/pandas.'),
  ('20000000-0000-0000-0000-000000000006', 'VoltEdge Systems', 'Junior Firmware Engineer', 'Oakland, CA', '2024-07-01', null, true, 'Own sensor-module firmware in C on FreeRTOS.');

insert into public.saved_searches (profile_id, name, query, filters, alerts_enabled)
values
  ('20000000-0000-0000-0000-000000000001', 'Backend roles in SF', 'backend engineer', '{"location": "San Francisco"}', true),
  ('20000000-0000-0000-0000-000000000002', 'SRE internships', 'site reliability', '{"employment_type": "internship"}', true),
  ('20000000-0000-0000-0000-000000000005', 'Remote data jobs', 'data analyst', '{"work_mode": "remote"}', false);

insert into public.skill_endorsements (candidate_id, skill_id, endorser_id)
values
  ('20000000-0000-0000-0000-000000000001', '50000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000002'),
  ('20000000-0000-0000-0000-000000000001', '50000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000007'),
  ('20000000-0000-0000-0000-000000000001', '50000000-0000-0000-0000-000000000003', '20000000-0000-0000-0000-000000000002'),
  ('20000000-0000-0000-0000-000000000003', '50000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000001'),
  ('20000000-0000-0000-0000-000000000006', '50000000-0000-0000-0000-000000000006', '20000000-0000-0000-0000-000000000005');

insert into public.profile_views (viewer_id, viewed_id, viewed_at)
values
  ('20000000-0000-0000-0000-000000000007', '20000000-0000-0000-0000-000000000001', now() - interval '2 days'),
  ('20000000-0000-0000-0000-000000000010', '20000000-0000-0000-0000-000000000001', now() - interval '1 day'),
  ('20000000-0000-0000-0000-000000000008', '20000000-0000-0000-0000-000000000002', now() - interval '3 days'),
  ('20000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000002', now() - interval '6 hours');

commit;
