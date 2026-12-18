import { Component, inject, OnInit, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { ProjetService } from '../../services/projet.service';
import { Projet } from '../../models/projet.model';

@Component({
  selector: 'app-projets',
  imports: [FormsModule],
  templateUrl: './projets.html',
  styleUrl: './projets.css'
})
export class ProjetsComponent implements OnInit {
  private service = inject(ProjetService);

  projets = signal<Projet[]>([]);
  showForm = signal(false);
  error = signal('');
  editMode = signal(false);
  current = signal<Projet>({ sujet: '' });

  ngOnInit() { this.load(); }

  load() {
    this.service.getAll().subscribe({
      next: data => { this.projets.set(data); this.error.set(''); },
      error: error => this.showError(error),
    });
  }

  openAdd() {
    this.current.set({ sujet: '' });
    this.editMode.set(false);
    this.showForm.set(true);
  }

  edit(p: Projet) {
    this.current.set({ ...p });
    this.editMode.set(true);
    this.showForm.set(true);
  }

  save() {
    const obs = this.editMode()
      ? this.service.update(this.current())
      : this.service.add(this.current());
    obs.subscribe({
      next: () => { this.load(); this.cancel(); },
      error: error => this.showError(error),
    });
  }

  delete(id: number) {
    if (confirm('Supprimer ce projet ?'))
      this.service.delete(id).subscribe({
        next: () => this.load(),
        error: error => this.showError(error),
      });
  }

  private showError(error: HttpErrorResponse) {
    if (error.status === 503) {
      this.error.set('Le service Projets est indisponible. Réessayez dans quelques instants.');
    } else if (error.status === 409) {
      this.error.set('Supprimez les détails associés avant de supprimer ce projet.');
    } else {
      this.error.set('L’opération sur les projets a échoué.');
    }
  }

  cancel() { this.showForm.set(false); }

  update(field: keyof Projet, value: string) {
    this.current.update(c => ({ ...c, [field]: value }));
  }
}
