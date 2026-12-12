// A missing sample never removes the panel or masquerades as a fresh sample.
export type ResourceSnapshot = {
  resources?: {available:boolean};
  resource_plan?: unknown;
  resource_stale?: boolean;
  resource_last_confirmed?: number;
};
export function retainResourceSnapshot<T extends ResourceSnapshot>(previous:T|null,incoming:T,now:number):T {
  if(incoming.resources?.available) return {...incoming,resource_stale:false,resource_last_confirmed:now};
  return {...incoming,resources:previous?.resources??incoming.resources,
    resource_plan:previous?.resource_plan??incoming.resource_plan,
    resource_stale:true,resource_last_confirmed:previous?.resource_last_confirmed};
}
