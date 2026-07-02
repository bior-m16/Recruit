-- ============================================================================
-- Recruit: Supabase Storage buckets + object policies
--
-- Path convention for every bucket: "<bucket>/{owner_id}/<filename>", so
-- (storage.foldername(name))[1] always identifies the owning profile or
-- company. This lets ownership be checked without a lookup table.
-- ============================================================================

insert into storage.buckets (id, name, public)
values
  ('avatars', 'avatars', true),
  ('company-logos', 'company-logos', true),
  ('resumes', 'resumes', false)
on conflict (id) do nothing;

-- Avatars: public read, owner-only write. avatars/{profile_id}/filename
create policy "avatars_public_read" on storage.objects for select
  using (bucket_id = 'avatars');

create policy "avatars_owner_write" on storage.objects for insert to authenticated
  with check (bucket_id = 'avatars' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "avatars_owner_update" on storage.objects for update to authenticated
  using (bucket_id = 'avatars' and (storage.foldername(name))[1] = auth.uid()::text)
  with check (bucket_id = 'avatars' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "avatars_owner_delete" on storage.objects for delete to authenticated
  using (bucket_id = 'avatars' and (storage.foldername(name))[1] = auth.uid()::text);

-- Company logos: public read, write restricted to company managers.
-- company-logos/{company_id}/filename
create policy "company_logos_public_read" on storage.objects for select
  using (bucket_id = 'company-logos');

create policy "company_logos_managers_write" on storage.objects for insert to authenticated
  with check (
    bucket_id = 'company-logos'
    and public.is_company_member(((storage.foldername(name))[1])::uuid, array['owner','recruiter'])
  );

create policy "company_logos_managers_update" on storage.objects for update to authenticated
  using (
    bucket_id = 'company-logos'
    and public.is_company_member(((storage.foldername(name))[1])::uuid, array['owner','recruiter'])
  )
  with check (
    bucket_id = 'company-logos'
    and public.is_company_member(((storage.foldername(name))[1])::uuid, array['owner','recruiter'])
  );

create policy "company_logos_managers_delete" on storage.objects for delete to authenticated
  using (
    bucket_id = 'company-logos'
    and public.is_company_member(((storage.foldername(name))[1])::uuid, array['owner','recruiter'])
  );

-- Resumes: private. resumes/{candidate_id}/filename
-- Readable by the owning candidate, and by employer members of a company
-- that has an application referencing this exact resume path (the "readable
-- by owner and employer on application only" rule from the product spec).
create policy "resumes_owner_read" on storage.objects for select to authenticated
  using (
    bucket_id = 'resumes'
    and (
      (storage.foldername(name))[1] = auth.uid()::text
      or exists (
        select 1
        from public.applications a
        join public.jobs j on j.id = a.job_id
        where a.resume_url_snapshot = name
          and public.is_company_member(j.company_id)
      )
      or public.is_platform_admin()
    )
  );

create policy "resumes_owner_write" on storage.objects for insert to authenticated
  with check (bucket_id = 'resumes' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "resumes_owner_update" on storage.objects for update to authenticated
  using (bucket_id = 'resumes' and (storage.foldername(name))[1] = auth.uid()::text)
  with check (bucket_id = 'resumes' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "resumes_owner_delete" on storage.objects for delete to authenticated
  using (bucket_id = 'resumes' and (storage.foldername(name))[1] = auth.uid()::text);
