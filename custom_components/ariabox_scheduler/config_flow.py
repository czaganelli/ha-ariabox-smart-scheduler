import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector as s
from . import DOMAIN

def number(lo,hi,step=1):
    return s.NumberSelector(s.NumberSelectorConfig(min=lo,max=hi,step=step,mode=s.NumberSelectorMode.BOX))
def entity(domain,multiple=False):
    return s.EntitySelector(s.EntitySelectorConfig(domain=domain,multiple=multiple))
def schema(fields,data):
    return vol.Schema({vol.Required(k,default=data.get(k,d)):v for k,d,v in fields})
GENERAL=[('enabled',False,bool),('monitor_only',True,bool),('winter',20,number(10,30,.5)),('summer',26,number(10,30,.5)),('winter_month',10,number(1,12)),('winter_day',15,number(1,31)),('summer_month',4,number(1,12)),('summer_day',15,number(1,31)),('delta',.5,number(0,5,.5)),('lock',True,bool),('lock_delay',30,number(0,600)),('adaptive',True,bool),('learning_days',10,number(7,90)),('max_advance',360,number(30,720)),('fallback_advance',120,number(0,720)),('advance_margin',20,number(0,30)),('min_on',900,number(0,3600)),('min_off',600,number(0,3600)),('fv',False,bool),('export_positive',True,bool),('power_kw',False,bool),('reserve',5,number(0,500)),('surplus_step',10,number(1,500)),('max_offset',2,number(0,5,.5))]
class Flow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    async def async_step_user(self,user_input=None):
        if self._async_current_entries(): return self.async_abort(reason='single_instance_allowed')
        if user_input is not None:return self.async_create_entry(title='Ariabox Smart Scheduler',data={})
        return self.async_show_form(step_id='user',data_schema=vol.Schema({}))
    @staticmethod
    def async_get_options_flow(config_entry):return Options()
class Options(config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        return self.async_show_menu(step_id='init',menu_options=['general','sources','group','edit_group','delete_group','help'])
    async def async_step_help(self,user_input=None):
        """Show documentation without modifying scheduler configuration."""
        if user_input is not None:
            return await self.async_step_init()
        return self.async_show_form(step_id='help',data_schema=vol.Schema({}))
    def save(self,**changes):return self.async_create_entry(title='',data={**self.config_entry.options,**changes})
    async def async_step_general(self,user_input=None):
        errors={}
        if user_input is not None:
            import datetime
            try:
                a=datetime.date(2001,int(user_input['winter_month']),int(user_input['winter_day']))
                b=datetime.date(2001,int(user_input['summer_month']),int(user_input['summer_day']))
                if a==b:raise ValueError()
            except ValueError:errors['base']='invalid_dates'
            if not errors:return self.save(**user_input)
        return self.async_show_form(step_id='general',data_schema=schema(GENERAL,user_input or self.config_entry.options),errors=errors)
    async def async_step_sources(self,user_input=None):
        keys={'closure':'calendar','holiday':'calendar','outdoor':'sensor','power':'sensor','block':'input_boolean'}
        if user_input is not None:return self.save(**{k:user_input.get(k,'') for k in keys})
        old=self.config_entry.options
        return self.async_show_form(step_id='sources',data_schema=vol.Schema({(vol.Optional(k,default=old[k]) if old.get(k) else vol.Optional(k)):entity(v) for k,v in keys.items()}))
    def group_summary(self,groups):
        lines=[]
        for name,g in sorted(groups.items()):
            units=g.get('units',[])
            lines.append(f"**{name}** — {g.get('calendar','—')} ({len(units)} Ariabox)")
            for unit in units:
                state=self.hass.states.get(unit)
                label=state.name if state else unit
                lines.append(f"- {label} (`{unit}`)" if label!=unit else f"- `{unit}`")
            lines.append("")
        return "\n".join(lines) or "Nessun gruppo creato."
    def group_selector(self,groups):
        return s.SelectSelector(s.SelectSelectorConfig(options=[s.SelectOptionDict(value=name,label=f"{name} — {g.get('calendar','—')} ({len(g.get('units',[]))} Ariabox)") for name,g in sorted(groups.items())],mode=s.SelectSelectorMode.DROPDOWN))
    async def async_step_group(self,user_input=None):
        groups=self.config_entry.options.get('groups',{})
        errors={}
        if user_input is not None:
            self.name=user_input['name'].strip()
            if not self.name:errors['name']='empty_name'
            elif any(self.name.casefold()==n.casefold() for n in groups):errors['name']='duplicate_name'
            else:return await self.async_step_members()
        return self.async_show_form(step_id='group',data_schema=vol.Schema({vol.Required('name',default=(user_input or {}).get('name','')):str}),errors=errors,description_placeholders={'groups':self.group_summary(groups)})
    async def async_step_edit_group(self,user_input=None):
        groups=self.config_entry.options.get('groups',{})
        if not groups:return self.async_abort(reason='no_groups')
        if user_input is not None and user_input['name'] in groups:
            self.name=user_input['name']
            return await self.async_step_members()
        return self.async_show_form(step_id='edit_group',data_schema=vol.Schema({vol.Required('name'):self.group_selector(groups)}),description_placeholders={'groups':self.group_summary(groups)})
    async def async_step_members(self,user_input=None):
        groups=dict(self.config_entry.options.get('groups',{}));old=groups.get(self.name,{})
        errors={}
        if user_input is not None:
            if not user_input['units']:errors['base']='empty_group'
            elif any(set(user_input['units']) & set(g['units']) for n,g in groups.items() if n!=self.name):errors['base']='duplicate_unit'
            else:
                groups[self.name]=user_input
                return self.save(groups=groups)
        assigned=sorted({u for n,g in groups.items() if n!=self.name for u in g.get('units',[])})
        unit_selector=s.EntitySelector(s.EntitySelectorConfig(domain='climate',multiple=True,exclude_entities=assigned))
        fields=[('calendar',old.get('calendar',''),entity('calendar')),('units',old.get('units',[]),unit_selector),('enabled',old.get('enabled',True),bool),('monitor_only',old.get('monitor_only',False),bool),('inherit',old.get('inherit',True),bool),('winter',old.get('winter',20),number(10,30,.5)),('summer',old.get('summer',26),number(10,30,.5)),('eco',old.get('eco',True),bool),('adaptive',old.get('adaptive',True),bool),('priority',old.get('priority',1),number(1,100)),('start_gap',old.get('start_gap',0),number(0,60)),('vacation_protection',old.get('vacation_protection',False),bool),('vacation_temp',old.get('vacation_temp',10),number(5,15,.5)),('vacation_hysteresis',old.get('vacation_hysteresis',1),number(.5,2,.5))]
        return self.async_show_form(step_id='members',data_schema=vol.Schema({(vol.Required(k,default=(user_input or {}).get(k,d)) if d!='' or k in (user_input or {}) else vol.Required(k)):v for k,d,v in fields}),errors=errors,description_placeholders={'name':self.name,'groups':self.group_summary(groups)})
    async def async_step_delete_group(self,user_input=None):
        groups=dict(self.config_entry.options.get('groups',{}))
        if not groups:return self.async_abort(reason='no_groups')
        if user_input is not None:
            groups.pop(user_input['name'],None);return self.save(groups=groups)
        return self.async_show_form(step_id='delete_group',data_schema=vol.Schema({vol.Required('name'):self.group_selector(groups)}))
