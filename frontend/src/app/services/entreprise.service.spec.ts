import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { EntrepriseService } from './entreprise.service';

describe('EntrepriseService', () => {
  let service: EntrepriseService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    service = TestBed.inject(EntrepriseService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('reads the company collection through the application API', () => {
    const company = { id: 4, nom: 'Entreprise', adresse: 'Tunis' };
    service.getAll().subscribe(result => expect(result).toEqual([company]));
    http.expectOne({ method: 'GET', url: '/api/entreprise/all' }).flush([company]);
  });

  it('sends the edited company and preserves its identifier', () => {
    const company = { id: 4, nom: 'Entreprise', adresse: 'Sfax' };
    service.update(company).subscribe(result => expect(result).toEqual(company));
    const request = http.expectOne({ method: 'PUT', url: '/api/entreprise/update' });
    expect(request.request.body).toEqual(company);
    request.flush(company);
  });

  it('deletes only the requested company', () => {
    service.delete(8).subscribe();
    http.expectOne({ method: 'DELETE', url: '/api/entreprise/delete/8' }).flush(null, { status: 204, statusText: 'No Content' });
  });
});
