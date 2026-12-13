import { Routes } from '@angular/router';
import { ControlCenter } from './control-center';

export const controlCenterRoutes: Routes = [
  { path: '', pathMatch: 'full', component: ControlCenter, title: 'DevOps Control Center' },
  { path: 'validation/:id', component: ControlCenter, data: { section: 'validation' }, title: 'Validation Lab · DevOps' },
  { path: 'ci/:id', component: ControlCenter, data: { section: 'ci' }, title: 'Exécution Jenkins · DevOps' },
  { path: ':section', component: ControlCenter, title: 'DevOps Control Center' },
];
